# Shortcuts: code before the model

Code: `apps/api/app/agent/shortcuts/`, `apps/api/app/services/checkout.py`

**Problem.** Asking a model to answer "thank you" costs time and tokens. Asking a model whether "yes" means "charge me Rs 6,100" is dangerous.

| Message | Handled by | Result |
|---|---|---|
| "yes", "hajur", or the button under an offer | `CheckoutService` | The order is placed |
| "no" to an offer | `CheckoutService` | The offer is cancelled |
| A transaction code such as `CP-7K2M9X` | `CheckoutService` | The payment goes to staff for a check |
| "I want to talk to a human" | `AskForStaffShortcut` | Staff take over. No model may talk the customer out of it |
| "thanks", "dhanyabad", "धन्यवाद" | `ThanksShortcut` | A fixed friendly answer |

A shortcut must match only messages with **one possible meaning**. "Ok" is not in the thanks list, because it can mean "yes, order it". "Yes, but in red" is not a yes; it goes to the model.

A written "yes" counts only if the offer is the newest message from the store. A button carries the id of its own offer, so an old button cannot confirm a new offer.

**Add one.** Subclass `Shortcut`, return an answer or `None`, and add an instance in `app/agent/factory.py`.
