# Feedkhata business rules

Aligned with Spec v1.0 (Google Doc).

- Every purchase creates one batch per item with its own buy/sell price.
- Sales allocate stock FIFO (oldest batch first) with `FOR UPDATE` locks.
- Sale item rate overrides apply only to that sale line; batch sell prices stay unchanged.
- Payment modes: cash, upi, credit. The app records modes only; it does not process payments.
- Cash/UPI sale: `paid_amount <= total`; remainder is due and requires a customer.
- Credit sale: `paid_amount = 0`, customer required.
- Walk-in (no customer): cash/upi and full payment only.
- Customer/supplier payments are cash/upi only and cannot exceed current due/payable.
- Void sale restores qty to original batches and reverses ledger/book effects (soft delete).
- Purchase edit/delete only when every batch is untouched (`qty_remaining = qty_purchased`).
- Stock adjustments target a batch; remaining cannot go below 0 or above purchased qty.
- Sale-level discount cannot exceed subtotal. Profit = sum(qty × (rate − buy)) − discount.
- Books (cash/UPI) and dues are derived from ledger/cash-book entries.
- Money: 2 decimals, half-up at line level. Quantity: up to 3 decimals.
