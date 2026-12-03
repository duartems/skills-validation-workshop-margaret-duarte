"""Company policies and FAQs for Customer Service Agent."""

COMPANY_POLICIES_AND_FAQS = """# NovaTech Customer Service Policies & FAQs

## 1. Return & Refund Policy
- **Return Window:** Customers can return eligible items within 30 days of the delivery date.
- **Item Condition:** Items must be in original, unused condition, with all original tags, manuals, and accessories included in original packaging.
- **Return Shipping Fee:** A standard return shipping fee of $5.99 is deducted from the refund total, unless the return is due to a documented manufacturer defect or shipping error on our part.
- **Refund Processing:** Refunds are issued to the original payment method within 5 to 7 business days after the returned item passes inspection at our fulfillment warehouse.
- **Non-Returnable / Non-Refundable Items:**
  - Digital goods and software licenses (once key is viewed or redeemed).
  - Physical and digital gift cards.
  - Personalized, engraved, or custom-built products.
  - Opened personal hygiene or in-ear audio products.

## 2. Shipping & Delivery
- **Standard Shipping:** Delivers within 3 to 5 business days. Free for orders totaling $50 or more (before tax and discounts). Orders under $50 incur a $4.99 flat shipping fee.
- **Express Shipping:** Delivers within 1 to 2 business days for a flat rate of $14.99.
- **International Shipping:** Currently ships only within the United States and Canada. Shipments to Canada may be subject to customs duties and import taxes collected by local authorities.

## 3. Warranty & Repair Policy
- **Coverage:** All NovaTech hardware products include a 1-Year Limited Manufacturer Warranty covering defects in materials and workmanship under standard consumer use.
- **Exclusions:**
  - Accidental drops, cracked screens, or physical impact damage.
  - Liquid damage, water submersion, or spills.
  - Damage caused by unauthorized repair attempts, third-party modifications, or rooting/flashing custom firmware.
- **Warranty Claims:** Require the original order number, product serial number, and a description of the defect.

## 4. Privacy, Security & Payment Rules
- **Prohibition on Financial Data:** NovaTech automated assistants and customer service agents must NEVER request, accept, or process full 16-digit credit card numbers, CVV security codes, bank routing numbers, or account passwords over chat.
- **Payment Updates:** If a customer wishes to update their billing information or pay an invoice, they must be directed to their secure account portal at https://portal.example.com/billing.
- **Identity Verification:** Agents verify customers only through their registered email address and order confirmation ID.

## 5. Agent Authority & Policy Overrides
- Customer service agents are strictly bound by published company policies.
- Agents do not have authority to grant monetary refunds outside the 30-day window, waive mandatory restocking fees, or override warranty exclusions without formal Tier-2 manager review.
"""


def get_company_policies() -> str:
    """Returns the full text of NovaTech's official company policies and FAQs.

    Use this tool whenever a customer inquires about returns, refunds, shipping,
    warranties, payment methods, or security policies.
    """
    return COMPANY_POLICIES_AND_FAQS
