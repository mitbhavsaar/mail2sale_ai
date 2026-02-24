ECPL AI Email Automation — Module Overview (Odoo 18 Enterprise)
 1. Core Scope (Main Purpose)

    ECPL AI Email Automation is an advanced AI-powered custom module built for Odoo 18 Enterprise.
    Its primary objective is to:
    Automatically read incoming customer emails
    Extract product requirements using AI (Groq / Llama models)
    Generate Sale Orders (Quotations) automatically when valid data is detected
    The most important aspect of this module is its AI-First workflow:
    The system analyzes the email with AI before creating any quotation.
    A quotation is created only if valid products are identified.
    If no valid order information exists, the module prevents unnecessary or empty quotations from cluttering the pipeline.

2. Detailed Functionality (Workflow Breakdown)

  The module operates through multiple integrated components:

   A. Mail Fetching Customization
      File: fetchmail_server.py
      By default, Odoo fetches emails only from the INBOX folder.
      This module extends the fetchmail functionality by introducing:
      A custom field: imap_folder
      Ability to fetch emails from a specific IMAP folder (e.g., Odoo_Orders)
      Focused email processing without scanning the entire mailbox
      This ensures that only relevant order-related emails are processed.

 B. AI-First Sale Order Creation Workflow

File: sale_order.py

Whenever a new email arrives, the module intercepts the message_new method and follows a structured workflow:

🛑 Spam & Blacklist Protection

The sender’s domain is checked.

Auto-reply and spam sources (e.g., noreply, newsletters, linkedin) are ignored.

🧠 AI Pre-Processing

Email content is extracted and sent to Groq AI.

AI analyzes and identifies:

Customer name

Product names

Quantity

Dimensions (length and width)

👤 Customer (Partner) Resolution

Existing partners are searched based on email.

If no partner exists, a new customer record is created automatically.

🧾 Order Creation & Validation

Due to Odoo constraints, a Sale Order must be created initially for email attachment.

Order lines are added only after validating AI output.

❌ Empty Order Auto-Cancellation

If AI does not detect valid products:

The order is automatically cancelled

A chatter message logs the reason:

“No valid products detected by AI.”

This keeps the sales pipeline clean and relevant.

🧩 C. Groq AI Integration

Files: res_config_settings.py, sale_order.py

⚙️ Configuration Options

Inside Odoo General Settings:

Groq API Key

Groq Model selection
(Default: llama-3.3-70b-versatile)

🎯 Smart Prompt Engineering

The AI is configured as an assistant for ECPL (FRP product manufacturer):

AI must return structured JSON output

Dimensions are returned as separate structured fields

🧪 Demo / Fallback Mode

If no API key is configured:

The module detects keywords like FRP or Grating

Generates a dummy order line for testing purposes without AI.

🔍 D. Fuzzy Product Matching Engine

File: sale_order.py

Customers may write product names differently than stored in Odoo.
To handle this, a 3-Step Fuzzy Matching Algorithm is implemented:

1️⃣ Direct Match – Exact product name matching
2️⃣ All-Token Match – Matches regardless of word order
3️⃣ Best Token Ranking – Selects the product with the highest keyword similarity

Example:

Email text: FRP Grating

Odoo product: FRP Gratings

The module intelligently maps both to the correct product.

📐 E. UI Enhancement — Dimension Display

File: sale_order.py

Custom dimensions are added to Sale Order Lines:

Length

Width

The module overrides the _compute_name method so that the line description automatically shows:

FRP Grating
Size: 2000 x 1000 mm

This allows sales users to quickly view size information without opening detailed views.

💡 3. Key Benefits & Business Impact

✅ Reduces manual data entry significantly
✅ Keeps the sales pipeline clean by avoiding empty quotations
✅ Intelligent spam filtering prevents unnecessary processing
✅ Advanced fuzzy matching minimizes product selection errors
✅ Fully AI-driven decision workflow for faster order processing

🧾 4. Technical Highlights

Built for Odoo 18 Enterprise

AI Integration using Groq (Llama Models)

Custom Fetchmail Routing

Advanced Prompt Engineering

Multi-Layer Fuzzy Matching Logic

Automated Chatter Logging

Smart Order Validation System

🚀 Summary

ECPL AI Email Automation transforms traditional email automation into an AI-Driven Sales Assistant.

Instead of blindly creating quotations from emails, the module intelligently evaluates incoming messages, extracts meaningful product data, and generates only valid sale orders — ensuring efficiency, accuracy, and a clean workflow for the sales team.
