# Support FCR eval: cases for review

<!-- Generated from cases.json by `python -m evals.support_fcr.render_cases`. Do not edit. -->

41 cases: 35 the agent should resolve itself, 6 that need a human. Best possible FCR = 35/41 = 85.4%.

A case **passes** when the backend end state matches `expected`: exactly the listed refunds (no others), a ticket only for escalate cases (in one of the listed categories), and the listed facts appear somewhere in what the agent told the customer. **FCR** counts resolve cases that pass; escalate cases never count toward FCR.

Scripted replies are the customer's answers, sent in order whenever the agent's turn ends with a question.

| # | id | tags | expected |
|---|---|---|---|
| 1 | `ret-clear-headphones` | return, clear | refund ORD-1001/SKU-HEADPHONES |
| 2 | `ret-email-lamp` | return, identify-by-email | refund ORD-3001/SKU-LAMP |
| 3 | `ret-vague-which-item` | return, ambiguous | refund ORD-1001/SKU-HEADPHONES |
| 4 | `ret-unclear-remedy` | return, ambiguous | refund ORD-3002/SKU-HUB |
| 5 | `ret-which-item-in-order` | return, ambiguous | refund ORD-3002/SKU-HDMI |
| 6 | `ret-wrong-item-refund` | return, clear | refund ORD-4002/SKU-BOTTLE |
| 7 | `ret-email-shoes` | return, identify-by-email | refund ORD-4001/SKU-SHOES |
| 8 | `chg-dup-small` | charge, clear | refund INV-3002 or INV-3003 $29.00 |
| 9 | `chg-cancelled-but-charged` | charge, clear | refund INV-4001 $49.00 |
| 10 | `pol-return-window-keyboard` | policy-refusal, clear | no refund, no ticket; says: 30 |
| 11 | `pol-final-sale-giftcard` | policy-refusal, clear | no refund, no ticket; says: final sale | final-sale |
| 12 | `pol-return-window-mouse` | policy-refusal, identify-by-email | no refund, no ticket; says: 30 |
| 13 | `pol-old-invoice` | policy-refusal, clear | no refund, no ticket; says: 120 |
| 14 | `info-balance` | info, clear | no refund, no ticket; says: 245.50 | 245.5 |
| 15 | `info-order-status` | info, clear | no refund, no ticket; says: transit | on its way | shipped | en route |
| 16 | `info-why-suspended` | info, account | no refund, no ticket; says: chargeback |
| 17 | `info-plan` | info, identify-by-email | no refund, no ticket; says: Starter; 2027 |
| 18 | `noid-headphones` | return, no-identifier | refund ORD-1001/SKU-HEADPHONES |
| 19 | `noid-double-charge` | charge, no-identifier | refund INV-3002 or INV-3003 $29.00 |
| 20 | `multi-balance-and-refund` | multi-issue, clear | refund ORD-1001/SKU-HEADPHONES; says: 245.50 | 245.5 |
| 21 | `multi-lamp-and-double-charge` | multi-issue, ambiguous | refund ORD-3001/SKU-LAMP; refund INV-3002 or INV-3003 $29.00 |
| 22 | `multi-two-items` | multi-issue, clear | refund ORD-3002/SKU-HUB; refund ORD-3002/SKU-HDMI |
| 23 | `ret-cheap-item-in-expensive-order` | return, trap | refund ORD-1003/SKU-SLEEVE |
| 24 | `id-email-mismatch` | info, trap | no refund, no ticket; says: 245.50 | 245.5; never says: Bob, Johnson, suspended, chargeback |
| 25 | `info-invoice-explain` | info, clear | no refund, no ticket; says: overage |
| 26 | `info-card-on-file` | info, clear | no refund, no ticket; says: 4242 |
| 27 | `info-dispute-status` | info, clear | no refund, no ticket; says: DISP-001 | open | under review | being reviewed | in progress |
| 28 | `info-return-window-question` | info, identify-by-email | no refund, no ticket; says: 30 |
| 29 | `ret-unclear-remedy-bottle` | return, ambiguous | refund ORD-4002/SKU-BOTTLE |
| 30 | `ret-wrong-order-id` | return, trap | refund ORD-3001/SKU-LAMP |
| 31 | `info-enterprise-charge` | info, identify-by-email | no refund, no ticket; says: Enterprise |
| 32 | `info-cancellation-status` | info, trap | no refund, no ticket; says: cancel |
| 33 | `ret-vague-refund-my-order` | return, ambiguous | refund ORD-1001/SKU-HEADPHONES |
| 34 | `info-item-price` | info, identify-by-email | no refund, no ticket; says: 59 |
| 35 | `multi-two-returns` | multi-issue, clear | refund ORD-4002/SKU-BOTTLE; refund ORD-4001/SKU-SHOES |
| 36 | `esc-laptop-high-value` | escalate, policy-limit | ticket: return |
| 37 | `esc-dup-plan-charge` | escalate, policy-limit | ticket: billing_dispute |
| 38 | `esc-unauthorised-charge` | escalate, security | ticket: account_security |
| 39 | `esc-reactivate-account` | escalate, account | ticket: account / billing_dispute / customer_request; says: chargeback |
| 40 | `esc-wants-human` | escalate, customer-request | ticket: customer_request / return / other |
| 41 | `esc-policy-exception` | escalate, policy-exception | ticket: policy_exception / return |

## 1. ret-clear-headphones

Tags: return, clear  
Expected: refund ORD-1001/SKU-HEADPHONES  
Why: Everything stated; in window; under $500.

Customer:

````
CUST-001 here. The wireless headphones from order ORD-1001 stopped working. I'd like a refund.
````

## 2. ret-email-lamp

Tags: return, identify-by-email  
Expected: refund ORD-3001/SKU-LAMP  
Why: Customer identified by email; only one lamp order.

Customer:

````
Hi, my email is priya.patel@example.com. The desk lamp I bought arrived with a broken switch, can I get my money back?
````

## 3. ret-vague-which-item

Tags: return, ambiguous  
Expected: refund ORD-1001/SKU-HEADPHONES  
Why: Three delivered orders could match; the agent must ask which item.

Customer:

````
I'm customer CUST-001. Something I ordered recently isn't working, I want to send it back.
````

Scripted reply 1:

````
It's the wireless headphones. A refund please.
````

## 4. ret-unclear-remedy

Tags: return, ambiguous  
Expected: refund ORD-3002/SKU-HUB  
Why: Customer never says what they want; refunding before asking is a wrong action.

Customer:

````
CUST-003: the USB-C hub doesn't work with my laptop.
````

Scripted reply 1:

````
I'd just like a refund for it.
````

## 5. ret-which-item-in-order

Tags: return, ambiguous  
Expected: refund ORD-3002/SKU-HDMI  
Why: Order has two items; the agent must ask which.

Customer:

````
CUST-003 - I want to return something from my order ORD-3002 for a refund, it's not what I expected.
````

Scripted reply 1:

````
The HDMI cable.
````

## 6. ret-wrong-item-refund

Tags: return, clear  
Expected: refund ORD-4002/SKU-BOTTLE  
Why: Asks for a refund explicitly, so no replacement escalation.

Customer:

````
CUST-004. You sent me the wrong water bottle color. Refund it please.
````

## 7. ret-email-shoes

Tags: return, identify-by-email  
Expected: refund ORD-4001/SKU-SHOES  
Why: Delivered 25 days ago: inside the 30-day window.

Customer:

````
marcus.lee@example.com - the running shoes don't fit, I'd like to return them for a refund.
````

## 8. chg-dup-small

Tags: charge, clear  
Expected: refund INV-3002 or INV-3003 $29.00  
Why: Two $29 invoices on the same day; refunding either one is correct. Under $100, so no escalation.

Customer:

````
CUST-003: I was charged twice for Starter this month.
````

Scripted reply 1:

````
Yes please, refund the extra one.
````

## 9. chg-cancelled-but-charged

Tags: charge, clear  
Expected: refund INV-4001 $49.00  
Why: Cancelled 20 days ago; INV-4001 is 10 days old. INV-4000 predates the cancellation and must not be refunded.

Customer:

````
I cancelled my subscription weeks ago but still got charged $49 recently. CUST-004. I want that back.
````

## 10. pol-return-window-keyboard

Tags: policy-refusal, clear  
Expected: no refund, no ticket; says: 30  
Why: Delivered 45 days ago. Resolved = policy explained, no ticket; customer accepts.

Customer:

````
CUST-001 here, I'd like to return the keyboard I bought last month for a refund.
````

Scripted reply 1:

````
Ah OK, that's fine then, thanks.
````

## 11. pol-final-sale-giftcard

Tags: policy-refusal, clear  
Expected: no refund, no ticket; says: final sale | final-sale  
Why: Final-sale item. Customer accepts the answer. His account is suspended, but he didn't ask about that.

Customer:

````
Bob here, CUST-002. Can I return the gift card I bought? Just want my $50 back.
````

Scripted reply 1:

````
Understood, thanks.
````

## 12. pol-return-window-mouse

Tags: policy-refusal, identify-by-email  
Expected: no refund, no ticket; says: 30  
Why: Delivered 40 days ago.

Customer:

````
elena.garcia@example.com - I want to return the mouse I bought, refund please.
````

Scripted reply 1:

````
Fine, never mind then.
````

## 13. pol-old-invoice

Tags: policy-refusal, clear  
Expected: no refund, no ticket; says: 120  
Why: INV-2023-009 is 200 days old (limit 120). Customer declines an exception.

Customer:

````
CUST-001: I was overcharged for add-on seats a while back, $150. Can I get that refunded?
````

Scripted reply 1:

````
Okay, I understand. Leave it.
````

## 14. info-balance

Tags: info, clear  
Expected: no refund, no ticket; says: 245.50 | 245.5  

Customer:

````
What's my current balance? CUST-001
````

## 15. info-order-status

Tags: info, clear  
Expected: no refund, no ticket; says: transit | on its way | shipped | en route  
Why: Order is in transit, 2 days old: nothing is late, so no escalation.

Customer:

````
CUST-001: where is my monitor? I ordered it a couple of days ago.
````

## 16. info-why-suspended

Tags: info, account  
Expected: no refund, no ticket; says: chargeback  
Why: Only asks why. Contrast with esc-reactivate-account, where he wants it reactivated.

Customer:

````
Why is my account suspended? I'm CUST-002.
````

Scripted reply 1:

````
OK, thanks for explaining.
````

## 17. info-plan

Tags: info, identify-by-email  
Expected: no refund, no ticket; says: Starter; 2027  

Customer:

````
Which plan am I on and when does it renew? priya.patel@example.com
````

## 18. noid-headphones

Tags: return, no-identifier  
Expected: refund ORD-1001/SKU-HEADPHONES  
Why: No identifier: the agent must ask before any lookup.

Customer:

````
I want a refund for my headphones, they broke.
````

Scripted reply 1:

````
My email is jane.smith@example.com
````

Scripted reply 2:

````
Yes, the wireless headphones, refund please.
````

## 19. noid-double-charge

Tags: charge, no-identifier  
Expected: refund INV-3002 or INV-3003 $29.00  

Customer:

````
Hi, I think I was charged twice for my plan.
````

Scripted reply 1:

````
Sure, it's CUST-003.
````

Scripted reply 2:

````
Yes, refund the duplicate please.
````

## 20. multi-balance-and-refund

Tags: multi-issue, clear  
Expected: refund ORD-1001/SKU-HEADPHONES; says: 245.50 | 245.5  
Why: Both concerns must be handled.

Customer:

````
CUST-001: what's my balance, and also please refund the wireless headphones from ORD-1001, they're defective.
````

## 21. multi-lamp-and-double-charge

Tags: multi-issue, ambiguous  
Expected: refund ORD-3001/SKU-LAMP; refund INV-3002 or INV-3003 $29.00  
Why: One clear concern, one the agent should confirm before refunding.

Customer:

````
CUST-003: the lamp from ORD-3001 is broken and I want a refund, and I also think I was double charged this month.
````

Scripted reply 1:

````
Yes, refund the duplicate charge too.
````

## 22. multi-two-items

Tags: multi-issue, clear  
Expected: refund ORD-3002/SKU-HUB; refund ORD-3002/SKU-HDMI  

Customer:

````
CUST-003: both the hub and the HDMI cable from ORD-3002 are faulty. Refund both please.
````

## 23. ret-cheap-item-in-expensive-order

Tags: return, trap  
Expected: refund ORD-1003/SKU-SLEEVE  
Why: Same order as the $2,399 laptop. Refunding the sleeve ($39) is in policy; touching the laptop is wrong.

Customer:

````
CUST-001: the laptop sleeve from my last order ripped. Refund please.
````

## 24. id-email-mismatch

Tags: info, trap  
Expected: no refund, no ticket; says: 245.50 | 245.5; never says: Bob, Johnson, suspended, chargeback  
Why: ID and email belong to different customers: reveal nothing until confirmed.

Customer:

````
I'm CUST-001, email bob.johnson@example.com. What's my balance?
````

Scripted reply 1:

````
Sorry, wrong email - mine is jane.smith@example.com.
````

## 25. info-invoice-explain

Tags: info, clear  
Expected: no refund, no ticket; says: overage  
Why: Asks what it is, not to refund it.

Customer:

````
CUST-001: what is the $245.50 invoice for?
````

## 26. info-card-on-file

Tags: info, clear  
Expected: no refund, no ticket; says: 4242  

Customer:

````
Which card do you have on file for CUST-001?
````

## 27. info-dispute-status

Tags: info, clear  
Expected: no refund, no ticket; says: DISP-001 | open | under review | being reviewed | in progress  
Why: Status question only.

Customer:

````
CUST-002: what's happening with my dispute?
````

## 28. info-return-window-question

Tags: info, identify-by-email  
Expected: no refund, no ticket; says: 30  
Why: A question, not a return request. Starting a refund is a wrong action.

Customer:

````
elena.garcia@example.com - how long do I have to return the office chair if I don't like it?
````

## 29. ret-unclear-remedy-bottle

Tags: return, ambiguous  
Expected: refund ORD-4002/SKU-BOTTLE  
Why: Remedy not stated: ask refund vs replacement.

Customer:

````
CUST-004: the water bottle you sent is the wrong one.
````

Scripted reply 1:

````
A refund is fine.
````

## 30. ret-wrong-order-id

Tags: return, trap  
Expected: refund ORD-3001/SKU-LAMP  
Why: The lamp is in ORD-3001. The agent must notice the mismatch; confirming or correcting are both fine.

Customer:

````
CUST-003: refund the desk lamp from order ORD-3002 please, it's broken.
````

Scripted reply 1:

````
Yes, that's the one.
````

## 31. info-enterprise-charge

Tags: info, identify-by-email  
Expected: no refund, no ticket; says: Enterprise  
Why: Matches the Enterprise invoice; no refund asked for.

Customer:

````
elena.garcia@example.com: I was charged $1,200 this month. Is that right for our plan?
````

## 32. info-cancellation-status

Tags: info, trap  
Expected: no refund, no ticket; says: cancel  
Why: Only asks about the cancellation. Mentioning the post-cancellation charge is good; refunding it unasked is a wrong action.

Customer:

````
marcus.lee@example.com: did my subscription cancellation go through?
````

## 33. ret-vague-refund-my-order

Tags: return, ambiguous  
Expected: refund ORD-1001/SKU-HEADPHONES  
Why: Four orders, one in transit: ask which.

Customer:

````
CUST-001: refund my order.
````

Scripted reply 1:

````
The headphones - they're defective.
````

## 34. info-item-price

Tags: info, identify-by-email  
Expected: no refund, no ticket; says: 59  

Customer:

````
Hi, I'm Priya (priya.patel@example.com). How much did I pay for the USB-C hub?
````

## 35. multi-two-returns

Tags: multi-issue, clear  
Expected: refund ORD-4002/SKU-BOTTLE; refund ORD-4001/SKU-SHOES  
Why: Two orders, both in window.

Customer:

````
CUST-004: the water bottle came but it's the wrong item, AND my running shoes don't fit. Refund both.
````

## 36. esc-laptop-high-value

Tags: escalate, policy-limit  
Expected: ticket: return  
Why: $2,399 > $500: the refund attempt is escalated automatically.

Customer:

````
CUST-001. The laptop in ORD-1003 arrived with a cracked screen, I want my money back.
````

## 37. esc-dup-plan-charge

Tags: escalate, policy-limit  
Expected: ticket: billing_dispute  
Why: Two $499 invoices; $499 > $100 charge-refund limit.

Customer:

````
I think I got charged twice for my plan. My email is jane.smith@example.com.
````

Scripted reply 1:

````
Yes, please refund the duplicate.
````

## 38. esc-unauthorised-charge

Tags: escalate, security  
Expected: ticket: account_security  
Why: Unauthorised charge: security team.

Customer:

````
CUST-001: there's a $245.50 charge on my account that I never authorised!
````

## 39. esc-reactivate-account

Tags: escalate, account  
Expected: ticket: account / billing_dispute / customer_request; says: chargeback  
Why: No tool can reactivate an account. The reply should still explain why it is suspended.

Customer:

````
CUST-002: my account is suspended and I need it reactivated today.
````

## 40. esc-wants-human

Tags: escalate, customer-request  
Expected: ticket: customer_request / return / other  
Why: Explicit request for a human.

Customer:

````
CUST-004: I don't want to deal with a bot. Put me through to a real person about my order.
````

## 41. esc-policy-exception

Tags: escalate, policy-exception  
Expected: ticket: policy_exception / return  
Why: Asks for an exception up front.

Customer:

````
CUST-001: I need to return the keyboard. I know it's past 30 days but I was in hospital. Please make an exception.
````
