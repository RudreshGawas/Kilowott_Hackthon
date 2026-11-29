import json
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Order, OrderItem, Communication, AgentRun
from app.gemini import draft_with_gemini
from app.config import settings


class OrderSupportAgent:
    """Tool-calling agent for order support queries."""
    
    def __init__(self, db: AsyncSession, store_id: int):
        self.db = db
        self.store_id = store_id
        self.tool_calls = []
    
    async def get_order(self, order_id: int) -> Optional[Dict[str, Any]]:
        """Get order details by internal ID."""
        result = await self.db.execute(
            select(Order).where(
                Order.store_id == self.store_id,
                Order.id == order_id,
                Order.deleted_at.is_(None),
            )
        )
        order = result.scalar_one_or_none()
        if not order:
            return None
        
        # Get line items
        items_result = await self.db.execute(
            select(OrderItem).where(OrderItem.order_id == order.id)
        )
        items = list(items_result.scalars())
        
        return {
            "id": order.id,
            "woo_order_id": order.woo_order_id,
            "status": order.woo_status,
            "crm_status": order.crm_status,
            "total": float(order.total),
            "currency": order.currency,
            "tracking_info": order.tracking_info,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "items": [
                {
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "price": float(item.price),
                }
                for item in items
            ],
        }
    
    async def get_order_by_woo_id(self, woo_order_id: int) -> Optional[Dict[str, Any]]:
        """Get order details by WooCommerce order ID."""
        result = await self.db.execute(
            select(Order).where(
                Order.store_id == self.store_id,
                Order.woo_order_id == woo_order_id,
                Order.deleted_at.is_(None),
            )
        )
        order = result.scalar_one_or_none()
        if not order:
            return None
        return await self.get_order(order.id)
    
    async def get_customer(self, email: str) -> Optional[Dict[str, Any]]:
        """Get customer by email."""
        result = await self.db.execute(
            select(Customer).where(
                Customer.store_id == self.store_id,
                Customer.email == email,
                Customer.deleted_at.is_(None),
            )
        )
        customer = result.scalar_one_or_none()
        if not customer:
            return None
        
        # Get recent orders
        orders_result = await self.db.execute(
            select(Order).where(
                Order.store_id == self.store_id,
                Order.customer_id == customer.id,
                Order.deleted_at.is_(None),
            ).order_by(Order.created_at.desc()).limit(5)
        )
        orders = list(orders_result.scalars())
        
        return {
            "id": customer.id,
            "woo_customer_id": customer.woo_customer_id,
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "total_spent": float(customer.total_spent),
            "order_count": customer.order_count,
            "segment": customer.segment,
            "churn_risk": customer.churn_risk,
            "recent_orders": [
                {
                    "id": o.id,
                    "woo_order_id": o.woo_order_id,
                    "status": o.woo_status,
                    "total": float(o.total),
                    "created_at": o.created_at.isoformat() if o.created_at else None,
                }
                for o in orders
            ],
        }
    
    async def get_customer_by_id(self, customer_id: int) -> Optional[Dict[str, Any]]:
        """Get customer by internal ID."""
        result = await self.db.execute(
            select(Customer).where(
                Customer.store_id == self.store_id,
                Customer.id == customer_id,
                Customer.deleted_at.is_(None),
            )
        )
        customer = result.scalar_one_or_none()
        if not customer:
            return None
        return {
            "id": customer.id,
            "woo_customer_id": customer.woo_customer_id,
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "total_spent": float(customer.total_spent),
            "order_count": customer.order_count,
            "segment": customer.segment,
            "churn_risk": customer.churn_risk,
        }
    
    async def get_tracking(self, order_id: int) -> Optional[str]:
        """Get tracking info for an order."""
        order_data = await self.get_order(order_id)
        if order_data:
            return order_data.get("tracking_info")
        return None
    
    async def draft_reply(
        self,
        customer_name: str,
        order_id: int,
        query: str,
        context: str = "",
    ) -> Dict[str, str]:
        """Generate a draft reply using Gemini."""
        order = await self.get_order(order_id)
        order_ref = f"order #{order['woo_order_id']}" if order else f"order #{order_id}"
        
        generated = await draft_with_gemini(
            customer_name=customer_name,
            order_id=order_id,
            woo_order_id=order["woo_order_id"] if order else None,
            woo_status=order["status"] if order else None,
            crm_status=order["crm_status"] if order else None,
        )
        
        if generated:
            return {
                "subject": generated.subject,
                "body": generated.body,
                "model": settings.gemini_model,
            }
        
        # Fallback template
        first_name = customer_name.split(" ")[0] if customer_name else "there"
        return {
            "subject": f"Re: Your inquiry about {order_ref}",
            "body": (
                f"Hi {first_name},\n\n"
                f"Thank you for reaching out about {order_ref}. "
                f"We've received your question: \"{query}\"\n\n"
                f"{context}\n\n"
                f"Our team will look into this and get back to you shortly.\n\n"
                f"Thanks,\nDemo Store"
            ),
            "model": "deterministic-template",
        }
    
    async def search_orders(
        self,
        customer_email: Optional[str] = None,
        status: Optional[str] = None,
        min_total: Optional[float] = None,
        max_total: Optional[float] = None,
        days_back: Optional[int] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Search orders with filters."""
        query = select(Order).where(
            Order.store_id == self.store_id,
            Order.deleted_at.is_(None),
        )
        
        if customer_email:
            customer = await self.get_customer(customer_email)
            if customer:
                query = query.where(Order.customer_id == customer["id"])
            else:
                return []
        
        if status:
            query = query.where(Order.woo_status == status)
        
        if min_total is not None:
            query = query.where(Order.total >= min_total)
        
        if max_total is not None:
            query = query.where(Order.total <= max_total)
        
        if days_back:
            from datetime import timedelta
            cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
            query = query.where(Order.created_at >= cutoff)
        
        query = query.order_by(Order.created_at.desc()).limit(limit)
        
        result = await self.db.execute(query)
        orders = list(result.scalars())
        
        return [
            {
                "id": o.id,
                "woo_order_id": o.woo_order_id,
                "status": o.woo_status,
                "crm_status": o.crm_status,
                "total": float(o.total),
                "currency": o.currency,
                "tracking_info": o.tracking_info,
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in orders
        ]
    
    def log_tool_call(self, tool_name: str, args: Dict[str, Any], result: Any) -> None:
        """Log a tool call for audit trail."""
        self.tool_calls.append({
            "tool": tool_name,
            "args": args,
            "result_summary": str(result)[:200] if result else None,
        })
    
    async def process_query(
        self,
        query: str,
        customer_id: Optional[int] = None,
        order_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Process a natural language query using tool-calling.
        This is a simplified version - in production you'd use function calling with an LLM.
        """
        self.tool_calls = []
        
        # Simple keyword-based routing for demo
        query_lower = query.lower()
        
        # Determine what tools to call
        if "track" in query_lower or "ship" in query_lower or "where is" in query_lower:
            # Tracking query
            if order_id:
                tracking = await self.get_tracking(order_id)
                self.log_tool_call("get_tracking", {"order_id": order_id}, tracking)
                order = await self.get_order(order_id)
                
                if tracking:
                    reply = await self.draft_reply(
                        customer_name=order.get("customer_name", "there") if order else "there",
                        order_id=order_id,
                        query=query,
                        context=f"Tracking info: {tracking}",
                    )
                else:
                    reply = await self.draft_reply(
                        customer_name=order.get("customer_name", "there") if order else "there",
                        order_id=order_id,
                        query=query,
                        context="No tracking information available yet.",
                    )
                
                return {
                    "reply": reply,
                    "tool_calls": self.tool_calls,
                    "data": {"order": order, "tracking": tracking},
                }
        
        elif "order" in query_lower and ("status" in query_lower or "update" in query_lower):
            # Order status query
            if order_id:
                order = await self.get_order(order_id)
                self.log_tool_call("get_order", {"order_id": order_id}, order)
                
                reply = await self.draft_reply(
                    customer_name=order.get("customer_name", "there") if order else "there",
                    order_id=order_id,
                    query=query,
                    context=f"Current status: {order['status'] if order else 'Unknown'}",
                )
                
                return {
                    "reply": reply,
                    "tool_calls": self.tool_calls,
                    "data": {"order": order},
                }
        
        elif "history" in query_lower or "past orders" in query_lower or "previous" in query_lower:
            # Order history query
            customer = None
            if customer_id:
                customer = await self.get_customer_by_id(customer_id)
            elif order_id:
                order = await self.get_order(order_id)
                if order and order.get("customer_id"):
                    customer = await self.get_customer_by_id(order["customer_id"])
            
            if customer:
                orders = await self.search_orders(customer_email=customer["email"], limit=10)
                self.log_tool_call("search_orders", {"customer_email": customer["email"]}, orders)
                
                reply = await self.draft_reply(
                    customer_name=customer["name"],
                    order_id=orders[0]["id"] if orders else 0,
                    query=query,
                    context=f"Found {len(orders)} recent orders.",
                )
                
                return {
                    "reply": reply,
                    "tool_calls": self.tool_calls,
                    "data": {"customer": customer, "orders": orders},
                }
        
        # Default: general inquiry
        reply = await self.draft_reply(
            customer_name="there",
            order_id=order_id or 0,
            query=query,
        )
        
        return {
            "reply": reply,
            "tool_calls": self.tool_calls,
            "data": {},
        }


async def run_order_support_agent(
    db: AsyncSession,
    store_id: int,
    query: str,
    customer_id: Optional[int] = None,
    order_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Run the order support agent and log the run."""
    agent = OrderSupportAgent(db, store_id)
    result = await agent.process_query(query, customer_id, order_id)
    
    # Log agent run
    db.add(AgentRun(
        store_id=store_id,
        agent_name="order_support",
        prompt_version="v1",
        model=result["reply"].get("model", "gemini"),
        input=json.dumps({
            "query": query,
            "customer_id": customer_id,
            "order_id": order_id,
        }),
        tool_calls=json.dumps(agent.tool_calls),
        output=json.dumps(result["reply"]),
        status="completed",
    ))
    await db.commit()
    
    return result


# NL Query Types
class NLQueryType:
    CUSTOMERS = "customers"
    ORDERS = "orders"
    COMMUNICATIONS = "communications"


class NLQueryFilters:
    """Structured filters for NL queries."""
    def __init__(self):
        self.query_type: str = NLQueryType.CUSTOMERS
        self.filters: Dict[str, Any] = {}
        self.limit: int = 50
        self.offset: int = 0
        self.order_by: Optional[str] = None
        self.order_desc: bool = True


async def parse_natural_language_query(query: str) -> NLQueryFilters:
    """
    Convert natural language query to structured filters using Gemini.
    Falls back to rule-based parsing if Gemini unavailable.
    """
    # Try Gemini first for structured output
    prompt = f"""
Convert this natural language query to a JSON filter object for a WooCommerce CRM database.

Query: "{query}"

Available fields:
- customers: woo_customer_id, email, name, phone, total_spent, order_count, last_order_at, segment, churn_risk, tags, created_at
- orders: woo_order_id, woo_status, crm_status, total, currency, tracking_info, created_at, customer_id
- communications: subject, body, status, channel, created_at, sent_at, customer_id, order_id

Return JSON with:
{{
  "query_type": "customers" | "orders" | "communications",
  "filters": {{}},
  "limit": 50,
  "order_by": "field_name",
  "order_desc": true
}}

Examples:
- "customers who spent over 5000" -> {{"query_type": "customers", "filters": {{"total_spent": {{">": 5000}}}}, "limit": 50}}
- "orders from last 30 days" -> {{"query_type": "orders", "filters": {{"created_at": {{">=": "2024-01-01"}}}}, "limit": 50}}
- "pending orders over 100" -> {{"query_type": "orders", "filters": {{"woo_status": "pending", "total": {{">": 100}}}}, "limit": 50}}
- "at risk customers" -> {{"query_type": "customers", "filters": {{"churn_risk": "high"}}, "limit": 50}}

Only return valid JSON, no explanation.
"""

    try:
        # Use a simple approach with the existing draft_with_gemini but we need JSON output
        # For now, use rule-based parsing as fallback
        pass
    except Exception:
        pass
    
    # Rule-based fallback parsing
    return parse_nl_query_rule_based(query)


def parse_nl_query_rule_based(query: str) -> NLQueryFilters:
    """Rule-based NL query parsing as fallback."""
    from datetime import datetime, timedelta, timezone
    
    query_lower = query.lower()
    filters = NLQueryFilters()
    
    # Determine query type
    if any(word in query_lower for word in ["customer", "buyer", "client", "user"]):
        filters.query_type = NLQueryType.CUSTOMERS
    elif any(word in query_lower for word in ["order", "purchase", "sale"]):
        filters.query_type = NLQueryType.ORDERS
    elif any(word in query_lower for word in ["email", "message", "communication", "draft", "sent"]):
        filters.query_type = NLQueryType.COMMUNICATIONS
    
    # Parse filters
    import re
    
    # Spend filters: "spent over 5000", "spent more than 5000", "spent > 5000"
    spend_match = re.search(r'spent\s+(over|more than|greater than|>)\s+(\d+(?:\.\d+)?)', query_lower)
    if spend_match:
        filters.filters["total_spent"] = {">": float(spend_match.group(2))}
    
    spend_match = re.search(r'spent\s+(under|less than|<)\s+(\d+(?:\.\d+)?)', query_lower)
    if spend_match:
        filters.filters["total_spent"] = {"<": float(spend_match.group(2))}
    
    # Order count: "more than 5 orders", "ordered 5 times"
    order_count_match = re.search(r'(?:orders?|purchases?)\s+(more than|over|>)\s+(\d+)', query_lower)
    if order_count_match:
        filters.filters["order_count"] = {">": int(order_count_match.group(2))}
    
    # Time filters: "last 30 days", "past 60 days", "in the last 90 days"
    time_match = re.search(r'(?:last|past|in the last)\s+(\d+)\s*(day|week|month)s?', query_lower)
    if time_match:
        value = int(time_match.group(1))
        unit = time_match.group(2)
        delta = None
        if unit == "day":
            delta = timedelta(days=value)
        elif unit == "week":
            delta = timedelta(weeks=value)
        elif unit == "month":
            delta = timedelta(days=value * 30)
        
        if delta:
            cutoff = (datetime.now(timezone.utc) - delta).isoformat()
            if filters.query_type == NLQueryType.CUSTOMERS:
                filters.filters["last_order_at"] = {">=": cutoff}
            else:
                filters.filters["created_at"] = {">=": cutoff}
    
    # Status filters
    statuses = ["pending", "processing", "on-hold", "completed", "cancelled", "refunded", "failed"]
    for status in statuses:
        if status in query_lower:
            if filters.query_type == NLQueryType.ORDERS:
                filters.filters["woo_status"] = status
            break
    
    # Segment filters
    segments = ["champions", "loyal", "potential loyalist", "new customer", "at risk", "cannot lose", "hibernating", "lost"]
    for segment in segments:
        if segment in query_lower:
            if filters.query_type == NLQueryType.CUSTOMERS:
                filters.filters["segment"] = segment.title()
            break
    
    # Churn risk
    for risk in ["critical", "high", "medium", "low"]:
        if risk in query_lower and "churn" in query_lower:
            if filters.query_type == NLQueryType.CUSTOMERS:
                filters.filters["churn_risk"] = risk
            break
    
    # Order total filters
    total_match = re.search(r'(?:order|total)\s+(over|more than|>)\s+(\d+(?:\.\d+)?)', query_lower)
    if total_match and filters.query_type == NLQueryType.ORDERS:
        filters.filters["total"] = {">": float(total_match.group(2))}
    
    total_match = re.search(r'(?:order|total)\s+(under|less than|<)\s+(\d+(?:\.\d+)?)', query_lower)
    if total_match and filters.query_type == NLQueryType.ORDERS:
        filters.filters["total"] = {"<": float(total_match.group(2))}
    
    # Limit
    limit_match = re.search(r'(?:top|first|limit)\s+(\d+)', query_lower)
    if limit_match:
        filters.limit = int(limit_match.group(1))
    
    return filters


async def execute_nl_query(
    db: AsyncSession,
    store_id: int,
    nl_filters: NLQueryFilters,
) -> Dict[str, Any]:
    """Execute structured query and return results."""
    from sqlalchemy import select, and_
    
    if nl_filters.query_type == NLQueryType.CUSTOMERS:
        query = select(Customer).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
        )
        
        # Apply filters
        for field, condition in nl_filters.filters.items():
            if field == "total_spent":
                if isinstance(condition, dict):
                    if ">" in condition:
                        query = query.where(Customer.total_spent > condition[">"])
                    if "<" in condition:
                        query = query.where(Customer.total_spent < condition["<"])
            elif field == "order_count":
                if isinstance(condition, dict):
                    if ">" in condition:
                        query = query.where(Customer.order_count > condition[">"])
                    if "<" in condition:
                        query = query.where(Customer.order_count < condition["<"])
            elif field == "last_order_at":
                if isinstance(condition, dict):
                    if ">=" in condition:
                        from datetime import datetime
                        cutoff = datetime.fromisoformat(condition[">="])
                        query = query.where(Customer.last_order_at >= cutoff)
            elif field == "segment":
                query = query.where(Customer.segment == condition)
            elif field == "churn_risk":
                query = query.where(Customer.churn_risk == condition)
        
        # Order by
        if nl_filters.order_by:
            order_col = getattr(Customer, nl_filters.order_by, Customer.total_spent)
            if nl_filters.order_desc:
                query = query.order_by(order_col.desc())
            else:
                query = query.order_by(order_col.asc())
        else:
            query = query.order_by(Customer.total_spent.desc())
        
        query = query.limit(nl_filters.limit).offset(nl_filters.offset)
        
        result = await db.execute(query)
        customers = list(result.scalars())
        
        return {
            "query_type": "customers",
            "count": len(customers),
            "results": [
                {
                    "id": c.id,
                    "woo_customer_id": c.woo_customer_id,
                    "email": c.email,
                    "name": c.name,
                    "phone": c.phone,
                    "total_spent": float(c.total_spent),
                    "order_count": c.order_count,
                    "last_order_at": c.last_order_at.isoformat() if c.last_order_at else None,
                    "segment": c.segment,
                    "churn_risk": c.churn_risk,
                }
                for c in customers
            ],
        }
    
    elif nl_filters.query_type == NLQueryType.ORDERS:
        query = select(Order).where(
            Order.store_id == store_id,
            Order.deleted_at.is_(None),
        )
        
        for field, condition in nl_filters.filters.items():
            if field == "woo_status":
                query = query.where(Order.woo_status == condition)
            elif field == "total":
                if isinstance(condition, dict):
                    if ">" in condition:
                        query = query.where(Order.total > condition[">"])
                    if "<" in condition:
                        query = query.where(Order.total < condition["<"])
            elif field == "created_at":
                if isinstance(condition, dict):
                    if ">=" in condition:
                        from datetime import datetime
                        cutoff = datetime.fromisoformat(condition[">="])
                        query = query.where(Order.created_at >= cutoff)
        
        if nl_filters.order_by:
            order_col = getattr(Order, nl_filters.order_by, Order.created_at)
            if nl_filters.order_desc:
                query = query.order_by(order_col.desc())
            else:
                query = query.order_by(order_col.asc())
        else:
            query = query.order_by(Order.created_at.desc())
        
        query = query.limit(nl_filters.limit).offset(nl_filters.offset)
        
        result = await db.execute(query)
        orders = list(result.scalars())
        
        return {
            "query_type": "orders",
            "count": len(orders),
            "results": [
                {
                    "id": o.id,
                    "woo_order_id": o.woo_order_id,
                    "customer_id": o.customer_id,
                    "woo_status": o.woo_status,
                    "crm_status": o.crm_status,
                    "total": float(o.total),
                    "currency": o.currency,
                    "tracking_info": o.tracking_info,
                    "created_at": o.created_at.isoformat() if o.created_at else None,
                }
                for o in orders
            ],
        }
    
    elif nl_filters.query_type == NLQueryType.COMMUNICATIONS:
        query = select(Communication).where(
            Communication.store_id == store_id,
        )
        
        for field, condition in nl_filters.filters.items():
            if field == "status":
                query = query.where(Communication.status == condition)
            elif field == "channel":
                query = query.where(Communication.channel == condition)
        
        query = query.order_by(Communication.created_at.desc())
        query = query.limit(nl_filters.limit).offset(nl_filters.offset)
        
        result = await db.execute(query)
        comms = list(result.scalars())
        
        return {
            "query_type": "communications",
            "count": len(comms),
            "results": [
                {
                    "id": c.id,
                    "customer_id": c.customer_id,
                    "order_id": c.order_id,
                    "subject": c.subject,
                    "status": c.status,
                    "channel": c.channel,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "sent_at": c.sent_at.isoformat() if c.sent_at else None,
                }
                for c in comms
            ],
        }
    
    return {"query_type": nl_filters.query_type, "count": 0, "results": [], "error": "Unknown query type"}


async def run_nl_query_agent(
    db: AsyncSession,
    store_id: int,
    natural_language_query: str,
) -> Dict[str, Any]:
    """Run NL query agent: parse -> validate -> execute."""
    # Parse natural language
    nl_filters = await parse_natural_language_query(natural_language_query)
    
    # Execute query
    result = await execute_nl_query(db, store_id, nl_filters)
    
    # Add parsed filters to result for transparency
    result["parsed_filters"] = {
        "query_type": nl_filters.query_type,
        "filters": nl_filters.filters,
        "limit": nl_filters.limit,
        "order_by": nl_filters.order_by,
        "order_desc": nl_filters.order_desc,
    }
    
    # Log agent run
    db.add(AgentRun(
        store_id=store_id,
        agent_name="nl_query",
        prompt_version="v1",
        model="deterministic",
        input=json.dumps({"query": natural_language_query}),
        tool_calls=json.dumps([{"tool": "parse_nl_query", "args": {"query": natural_language_query}}]),
        output=json.dumps(result),
        status="completed",
    ))
    await db.commit()
    
    return result