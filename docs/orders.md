# Orders and payments

Code: `app/services/order.py`, `checkout.py`, `payment.py`

**The most important rule:** the model talks, code sells.

```
model collects item, name, phone, city, address, payment
  └▶ prepare_order ─▶ code: product, price, stock, delivery fee, total ─▶ offer, written by code
customer: "yes" or button ─▶ code: lock stock, check price again, number the order
  └▶ cash on delivery │ FoneDey link │ FoneDey transfer + code
```

## What can go wrong, and what happens

| Case | Result |
|---|---|
| The customer says "yes" twice | One order. The second "yes" hears that it is already placed |
| "Yes", then quickly "when will it come?" | The question is answered and the offer is shown again. An unclear "yes" never orders |
| The price changed after the offer | The order is refused and a new offer is needed |
| Two customers want the last bag | The row is locked: one gets it, the other is told |
| Not paid within 30 minutes | The order is cancelled, the stock comes back, the customer is told |
| Paid after that | Marked *Needs refund*, and staff are called |
| The wallet is down | Up to 4 tries for the payment link, then staff continue. The order stays, with no time limit |
| Staff press *packed* before payment | Refused |

An offer is valid for 24 hours. Amounts are whole rupees.

An order and the message about it are saved in one transaction, so the customer always hears what happened.

## Payments

- **Wallet link.** The order is saved first; a job then asks the wallet for the link and sends it. The 30 minutes start with the link. The wallet calls us when something happened. We do not believe the call: a job asks the wallet for the payment and compares our reference and the amount. A forged or repeated call changes nothing.
- **Transfer.** The customer sends the code of the transfer. Code finds it in any message, also when staff own the chat or the AI is off. With several unpaid orders, or after the time is over, staff are called to match the money. Staff look into the store's own account and press *Money arrived* or *Not found*. A code can be used once. A screenshot is never proof.
- **Cash on delivery.** Nothing to check before sending.

## Details in the customer's own words

`prepare_order` compares the name, phone, city and address with what the customer wrote. A model once changed "srijana" to "Sri" and "kathmandu" to "Lalitpur". Such a call is refused, and the model must copy the customer's words or ask. Small spelling corrections pass. If the customer writes in Devanagari, only the phone number is checked. The customer also sees every detail before saying yes.
