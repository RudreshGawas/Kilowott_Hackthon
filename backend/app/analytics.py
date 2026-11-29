from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Order, Segment, AgentRun
from app.config import settings
from app.gemini import draft_with_gemini


async def compute_rfm_scores(db: AsyncSession, store_id: int) -> dict[int, dict]:
    """
    Compute RFM scores for all customers in a store.
    Returns dict mapping customer_id -> {recency, frequency, monetary, r_score, f_score, m_score}
    """
    # Get all non-deleted customers with their order aggregates
    result = await db.execute(
        select(
            Customer.id,
            Customer.total_spent,
            Customer.order_count,
            Customer.last_order_at,
        ).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
        )
    )
    customers = result.all()

    if not customers:
        return {}

    # Calculate recency in days for each customer
    now = datetime.now(timezone.utc)
    customer_data = []
    for c in customers:
        recency_days = None
        if c.last_order_at:
            if c.last_order_at.tzinfo is None:
                last_order = c.last_order_at.replace(tzinfo=timezone.utc)
            else:
                last_order = c.last_order_at
            recency_days = (now - last_order).days
        
        customer_data.append({
            "customer_id": c.id,
            "recency_days": recency_days,
            "frequency": c.order_count or 0,
            "monetary": float(c.total_spent or 0),
        })

    # Calculate quintile-based scores (1-5)
    # Recency: lower days = higher score (more recent)
    # Frequency: higher = higher score
    # Monetary: higher = higher score
    
    if len(customer_data) >= 5:
        # Sort for quintile calculation
        recency_vals = sorted([c["recency_days"] for c in customer_data if c["recency_days"] is not None])
        freq_vals = sorted([c["frequency"] for c in customer_data])
        monetary_vals = sorted([c["monetary"] for c in customer_data])
        
        def get_quintile_score(value, sorted_vals, reverse=False):
            if value is None:
                return 1
            idx = sorted_vals.index(value) if value in sorted_vals else 0
            # Handle duplicates by finding the right position
            count = sum(1 for v in sorted_vals if (v < value) != reverse)
            quintile = min(5, max(1, int((count / len(sorted_vals)) * 5) + 1))
            return 6 - quintile if reverse else quintile
        
        for c in customer_data:
            c["r_score"] = get_quintile_score(c["recency_days"], recency_vals, reverse=True)
            c["f_score"] = get_quintile_score(c["frequency"], freq_vals)
            c["m_score"] = get_quintile_score(c["monetary"], monetary_vals)
    else:
        # Small dataset: simple scoring
        for c in customer_data:
            c["r_score"] = 5 if (c["recency_days"] is not None and c["recency_days"] <= 30) else (3 if c["recency_days"] is not None else 1)
            c["f_score"] = min(5, max(1, c["frequency"]))
            c["m_score"] = min(5, max(1, int(c["monetary"] / 100) + 1))

    return {c["customer_id"]: c for c in customer_data}


def assign_segment(r_score: int, f_score: int, m_score: int) -> tuple[str, str]:
    """
    Assign segment based on RFM scores.
    Returns (segment_name, rationale)
    """
    rfm_sum = r_score + f_score + m_score
    
    # Champions: high everything
    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        return ("Champions", "Recent, frequent, high-value customers")
    
    # Loyal customers: high frequency, decent recency
    if f_score >= 4 and r_score >= 3:
        return ("Loyal Customers", "Frequent buyers who order regularly")
    
    # Potential loyalists: good frequency, recent
    if f_score >= 3 and r_score >= 4:
        return ("Potential Loyalists", "Recent customers with good frequency")
    
    # New customers: high recency, low frequency
    if r_score >= 4 and f_score <= 2:
        return ("New Customers", "Recent first-time or early buyers")
    
    # At risk: low recency, but were good customers
    if r_score <= 2 and f_score >= 3:
        return ("At Risk", "Haven't ordered recently but were frequent buyers")
    
    # Cannot lose them: high monetary, low recency
    if m_score >= 4 and r_score <= 2:
        return ("Cannot Lose Them", "High-value customers who haven't returned")
    
    # Hibernating: low everything but some history
    if r_score <= 2 and f_score <= 2 and m_score <= 3:
        return ("Hibernating", "Inactive customers with limited history")
    
    # Lost: very low scores
    if r_score == 1 and f_score == 1 and m_score <= 2:
        return ("Lost", "Long inactive, minimal purchase history")
    
    return ("Other", "Doesn't fit standard segments")


async def run_segmentation(db: AsyncSession, store_id: int) -> dict:
    """
    Run full RFM segmentation for a store.
    Updates customer.segment and creates Segment records.
    Returns summary stats.
    """
    # Compute RFM scores
    rfm_data = await compute_rfm_scores(db, store_id)
    
    # Get or create standard segments
    segment_definitions = {
        "Champions": "Recent, frequent, high-value customers",
        "Loyal Customers": "Frequent buyers who order regularly",
        "Potential Loyalists": "Recent customers with good frequency",
        "New Customers": "Recent first-time or early buyers",
        "At Risk": "Haven't ordered recently but were frequent buyers",
        "Cannot Lose Them": "High-value customers who haven't returned",
        "Hibernating": "Inactive customers with limited history",
        "Lost": "Long inactive, minimal purchase history",
        "Other": "Doesn't fit standard segments",
    }
    
    segment_map = {}
    for name, desc in segment_definitions.items():
        segment = await db.scalar(
            select(Segment).where(
                Segment.store_id == store_id,
                Segment.name == name,
            )
        )
        if not segment:
            segment = Segment(store_id=store_id, name=name, description=desc)
            db.add(segment)
            await db.flush()
        segment_map[name] = segment.id
    
    # Update customers
    segment_counts = {}
    for customer_id, data in rfm_data.items():
        segment_name, rationale = assign_segment(
            data["r_score"], data["f_score"], data["m_score"]
        )
        segment_id = segment_map[segment_name]
        
        customer = await db.scalar(
            select(Customer).where(Customer.id == customer_id)
        )
        if customer:
            customer.segment = segment_name
            # Store RFM details in tags as JSON-like string
            customer.tags = f"rfm:R{data['r_score']}F{data['f_score']}M{data['m_score']};recency_days:{data['recency_days']}"
        
        segment_counts[segment_name] = segment_counts.get(segment_name, 0) + 1
    
    # Log agent run
    db.add(AgentRun(
        store_id=store_id,
        agent_name="rfm_segmentation",
        prompt_version="v1",
        model="deterministic",
        input=f"store_id={store_id}",
        tool_calls="[]",
        output=str({"segments": segment_counts, "customers_processed": len(rfm_data)}),
        status="completed",
    ))
    
    await db.commit()
    
    return {
        "customers_processed": len(rfm_data),
        "segments": segment_counts,
    }


async def compute_churn_risk(db: AsyncSession, store_id: int) -> dict[int, dict]:
    """
    Compute churn risk for all customers.
    Returns dict mapping customer_id -> {churn_risk, risk_score, factors}
    """
    result = await db.execute(
        select(
            Customer.id,
            Customer.total_spent,
            Customer.order_count,
            Customer.last_order_at,
        ).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
        )
    )
    customers = result.all()
    
    now = datetime.now(timezone.utc)
    churn_data = {}
    
    for c in customers:
        risk_score = 0
        factors = []
        
        # Recency factor (0-40 points)
        if c.last_order_at:
            if c.last_order_at.tzinfo is None:
                last_order = c.last_order_at.replace(tzinfo=timezone.utc)
            else:
                last_order = c.last_order_at
            days_since = (now - last_order).days
            
            if days_since <= 30:
                risk_score += 0
            elif days_since <= 60:
                risk_score += 10
                factors.append("No order in 30-60 days")
            elif days_since <= 90:
                risk_score += 20
                factors.append("No order in 60-90 days")
            elif days_since <= 180:
                risk_score += 30
                factors.append("No order in 90-180 days")
            else:
                risk_score += 40
                factors.append("No order in 180+ days")
        else:
            risk_score += 40
            factors.append("Never ordered")
        
        # Frequency factor (0-30 points)
        if c.order_count == 0:
            risk_score += 30
            factors.append("Zero orders")
        elif c.order_count == 1:
            risk_score += 20
            factors.append("Only 1 order")
        elif c.order_count <= 3:
            risk_score += 10
            factors.append("Few orders (2-3)")
        
        # Monetary factor (0-30 points) - low spend = higher risk
        if c.total_spent == 0:
            risk_score += 30
            factors.append("Zero spend")
        elif float(c.total_spent) < 50:
            risk_score += 20
            factors.append("Low spend (<$50)")
        elif float(c.total_spent) < 200:
            risk_score += 10
            factors.append("Moderate spend (<$200)")
        
        # Determine risk level
        if risk_score >= 70:
            risk_level = "critical"
        elif risk_score >= 50:
            risk_level = "high"
        elif risk_score >= 30:
            risk_level = "medium"
        else:
            risk_level = "low"
        
        churn_data[c.id] = {
            "churn_risk": risk_level,
            "risk_score": risk_score,
            "factors": factors,
        }
    
    return churn_data


async def run_churn_scoring(db: AsyncSession, store_id: int) -> dict:
    """
    Run churn risk scoring for all customers.
    Updates customer.churn_risk.
    """
    churn_data = await compute_churn_risk(db, store_id)
    
    for customer_id, data in churn_data.items():
        customer = await db.scalar(
            select(Customer).where(Customer.id == customer_id)
        )
        if customer:
            customer.churn_risk = data["churn_risk"]
            # Append to tags
            existing_tags = customer.tags or ""
            customer.tags = f"{existing_tags};churn:{data['churn_risk']}:{data['risk_score']}"
    
    db.add(AgentRun(
        store_id=store_id,
        agent_name="churn_scoring",
        prompt_version="v1",
        model="deterministic",
        input=f"store_id={store_id}",
        tool_calls="[]",
        output=str({"customers_processed": len(churn_data)}),
        status="completed",
    ))
    
    await db.commit()
    
    risk_distribution = {}
    for data in churn_data.values():
        risk_distribution[data["churn_risk"]] = risk_distribution.get(data["churn_risk"], 0) + 1
    
    return {
        "customers_processed": len(churn_data),
        "risk_distribution": risk_distribution,
    }


async def run_daily_orchestrator(db: AsyncSession, store_id: int) -> dict:
    """
    Daily orchestrator: segmentation -> churn -> campaign proposals -> digest
    """
    # 1. Run segmentation
    seg_result = await run_segmentation(db, store_id)
    
    # 2. Run churn scoring
    churn_result = await run_churn_scoring(db, store_id)
    
    # 3. Generate campaign proposals (high-level)
    # Find at-risk high-value customers for win-back campaigns
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
            Customer.churn_risk.in_(["high", "critical"]),
            Customer.total_spent > 200,
        ).order_by(Customer.total_spent.desc()).limit(10)
    )
    winback_candidates = list(result.scalars())
    
    # Find new customers for welcome series
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
            Customer.segment == "New Customers",
        ).order_by(Customer.last_order_at.desc()).limit(10)
    )
    welcome_candidates = list(result.scalars())
    
    # 4. Log orchestrator run
    db.add(AgentRun(
        store_id=store_id,
        agent_name="daily_orchestrator",
        prompt_version="v1",
        model="deterministic",
        input=f"store_id={store_id}",
        tool_calls="[]",
        output=str({
            "segmentation": seg_result,
            "churn_scoring": churn_result,
            "winback_candidates": len(winback_candidates),
            "welcome_candidates": len(welcome_candidates),
        }),
        status="completed",
    ))
    
    await db.commit()
    
    return {
        "segmentation": seg_result,
        "churn_scoring": churn_result,
        "campaign_proposals": {
            "winback": [{"id": c.id, "name": c.name, "email": c.email, "total_spent": float(c.total_spent)} for c in winback_candidates],
            "welcome": [{"id": c.id, "name": c.name, "email": c.email} for c in welcome_candidates],
        },
    }