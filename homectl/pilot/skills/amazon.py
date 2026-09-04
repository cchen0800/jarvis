"""Amazon, and any shop shaped like it (the pretend one at /shop included).

What the model needs to know that the page does not say: which rows are
adverts, what "Prime" means for the delivery line, where the buy box is,
and that the order is never placed by a click of its own. Placing an
order is `place_order`, which reads the review page back to Chris and
waits for his yes under the caps. Adding to the cart is `confirm_click`,
which asks once.
"""
from __future__ import annotations

NAME = "amazon"
HOME = "https://www.amazon.com"

PROMPT = """This is a shop. Chris wants a thing bought, or found and priced. Work it like this:
- Search from the search box on the page (type into it, enter=true). Results are rows with a title, a price, a rating and a delivery line. Rows marked SPONSORED are adverts: skip them unless he asked for them.
- "Cheapest" means the lowest price among rows that fit what he asked for; "with Prime" means the delivery line says Prime or free delivery. Compare from the read; do not guess from memory.
- On a product page, pick the size or count he asked for with `select`, set the quantity, then use "Add to Cart". It comes back needs_confirm: call `confirm_click` with the ref. Do not use "Buy Now": anything that could bypass the review page is a ceremony action and is refused here.
- Go to the cart, then to checkout. On the review page, the one that shows the order total, the address and the card, call `place_order`. Never click "Place your order" yourself; that button is refused, and `place_order` is the only way through. It reads the page back to him and waits for his yes.
- After the order is placed, the confirmation page shows an order number. `place_order` reports it. Call `done` with the item, the total and the order number.
- If Amazon asks for a password, a code, or a captcha, call `stuck` and say what it asked for. Chris does those himself.
- If buying is switched off, `place_order` says so. Call `done` with what is in the cart and its total, and say buying is off.
"""
