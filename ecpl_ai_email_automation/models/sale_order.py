# -*- coding: utf-8 -*-
from odoo import models, api, _
import json
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """
        Override message_new to implement AI-FIRST Sale Order creation:

        1. Run Groq AI on the incoming email body BEFORE creating the SO.
        2. If AI extracts valid product lines → create SO + add order lines.
        3. If AI finds nothing valid → create SO (Odoo requires a record to attach
           the email to), immediately cancel it, and log the skip reason.
           This prevents empty quotations from appearing in the active pipeline.

        Also handles:
        - Blacklisted senders (LinkedIn, newsletters, etc.)
        - Partner creation from email
        - Unique sequence name to avoid UniqueViolation
        """
        if custom_values is None:
            custom_values = {}

        # ── Step 1: Blacklist filter ──────────────────────────────────────────
        email_blacklist = [
            'linkedin.com', 'noreply', 'no-reply', 'donotreply',
            'notifications', 'alerts', 'newsletter', 'marketing',
        ]
        sender_email = msg_dict.get('from', '').lower()
        if any(blocked in sender_email for blocked in email_blacklist):
            _logger.info("🚫 Ignoring email from blacklisted sender: %s", sender_email)
            from odoo.addons.base.models.ir_mail_server import MailDeliveryException
            raise MailDeliveryException(
                _("🚫 Ignoring email from blacklisted sender: %s") % sender_email
            )

        # ── Step 2: AI-FIRST — Extract requirements BEFORE creating the SO ───
        from odoo.tools import html2plaintext
        body_html = msg_dict.get('body', '')
        email_text = html2plaintext(body_html) if body_html else ''

        _logger.info(
            "🤖 [AI-First] Running AI extraction before SO creation. "
            "Email from: %s | Subject: %s",
            msg_dict.get('from', 'unknown'),
            msg_dict.get('subject', 'no subject')
        )

        extracted_json = {}
        ai_lines = []
        ai_error = None

        if email_text.strip():
            try:
                # Run Groq extraction
                extracted_json = self._ai_extract_with_groq(email_text)
                ai_lines = extracted_json.get('order_lines') or extracted_json.get('lines') or []
                _logger.info(
                    "✅ [AI-First] AI returned %d line(s) for email from %s",
                    len(ai_lines), msg_dict.get('from', 'unknown')
                )
            except Exception as e:
                ai_error = str(e)
                _logger.error("❌ [AI-First] AI call failed: %s", ai_error, exc_info=True)
        else:
            ai_error = "Empty email body"
            _logger.warning("⚠️ [AI-First] Empty email body — skipping AI extraction.")

        # ── Step 3: Partner resolution ────────────────────────────────────────
        if 'partner_id' not in custom_values:
            from odoo.tools import email_split
            sender_email_list = email_split(msg_dict.get('from', ''))
            sender_email = sender_email_list[0] if sender_email_list else msg_dict.get('from')

            partner = self.env['res.partner'].search(
                ['|', ('email', '=ilike', sender_email), ('email', 'ilike', sender_email)], limit=1
            )
            if not partner and msg_dict.get('author_id'):
                partner = self.env['res.partner'].browse(msg_dict.get('author_id'))
            
            if not partner:
                partner_name = (
                    msg_dict.get('from', '').split('<')[0].strip()
                    or msg_dict.get('from')
                )
                partner = self.env['res.partner'].create({
                    'name': partner_name,
                    'email': sender_email,
                })
            custom_values['partner_id'] = partner.id

        # ── Step 4: Unique sequence name ──────────────────────────────────────
        if 'name' not in custom_values or custom_values.get('name') != 'New':
            custom_values['name'] = 'New'

        # ── Step 5: Store subject as client reference ─────────────────────────
        if 'client_order_ref' not in custom_values:
            custom_values['client_order_ref'] = msg_dict.get('subject')

        # ── Step 6: Create the Sale Order (required by Odoo mail routing) ─────
        order = super(SaleOrder, self).message_new(msg_dict, custom_values=custom_values)

        # ── Step 7: Validate AI results and act accordingly ───────────────────
        valid_lines = self._validate_ai_lines(ai_lines)

        if valid_lines:
            # ✅ AI found valid products — create order lines
            self._create_order_lines_from_ai(order, valid_lines)
        else:
            # ❌ AI found nothing valid — cancel the SO to prevent empty quotation
            reason = ai_error or (
                "AI extracted no recognizable product lines from the email."
                if ai_lines else
                "AI returned an empty response."
            )
            _logger.warning(
                "⚠️ [AI-First] No valid products found for SO %s. "
                "Cancelling to prevent empty quotation. Reason: %s",
                order.name, reason
            )
            self._cancel_empty_order(order, reason, msg_dict)

        return order

    def _validate_ai_lines(self, ai_lines):
        """
        Validate the AI-extracted lines and return only those with a matched product.
        Returns a list of (line_data, product) tuples for valid lines.
        """
        if not ai_lines or not isinstance(ai_lines, list):
            return []

        valid = []
        for line_data in ai_lines:
            product_name = (line_data.get('product') or '').strip()
            if not product_name:
                continue
            product = self._fuzzy_find_product(product_name)
            if product:
                valid.append((line_data, product))
            else:
                _logger.warning(
                    "⚠️ [AI-First] No product match for: '%s'", product_name
                )
        if not valid and ai_lines:
            _logger.info("ℹ️ No valid products matched after fuzzy search for: %s", [l.get('product') for l in ai_lines])
        return valid

    def _create_order_lines_from_ai(self, order, valid_lines):
        """
        Create sale.order.line records from validated AI extraction results.
        valid_lines is a list of (line_data, product) tuples.
        """
        created_count = 0
        for line_data, product in valid_lines:
            qty = float(line_data.get('quantity') or line_data.get('qty', 1) or 1)
            length = float(line_data.get('length', 0) or 0)
            width = float(line_data.get('width', 0) or 0)
            price_unit = float(line_data.get('unit_price') or line_data.get('price', 0) or 0) or product.list_price

            line_vals = {
                'order_id': order.id,
                'product_id': product.id,
                'product_uom_qty': qty,
                'price_unit': price_unit,
                'length': length,
                'width': width,
            }
            if product.taxes_id:
                line_vals['tax_id'] = [(6, 0, product.taxes_id.ids)]

            line = self.env['sale.order.line'].create(line_vals)
            created_count += 1
            _logger.info(
                "✅ [SO %s] Line created: %s | Qty: %s | %sx%s | Price: %s",
                order.name, product.name, qty, length, width, price_unit
            )

        order.message_post(
            body=_(
                "✅ AI Extraction: Requirement extraction successful. "
                "Created %s order line(s) from incoming email."
            ) % created_count
        )
        _logger.info(
            "✅ [AI-First] SO %s created with %d line(s).", order.name, created_count
        )

    def _cancel_empty_order(self, order, reason, msg_dict):
        """
        Cancel a Sale Order that was created from an email but had no valid AI extraction.
        The SO is cancelled (not deleted) so the email is still archived and traceable.
        A clear warning message is posted to the chatter.
        """
        try:
            # Cancel the order to remove it from the active quotation pipeline
            order.action_cancel()
            _logger.info(
                "🚫 [AI-First] SO %s cancelled (no valid AI extraction). Reason: %s",
                order.name, reason
            )
        except Exception as cancel_err:
            _logger.error(
                "❌ [AI-First] Could not cancel SO %s: %s", order.name, cancel_err
            )

        # Post a clear chatter message explaining why the order was cancelled
        order.message_post(
            body=_(
                "🚫 AI Extraction — Sale Order Skipped:\n"
                "This email did not contain any matching FRP products.\n"
                "The Sale Order was created to save the email history, but was immediately CANCELLED.\n\n"
                "Reason: %s\n\n"
                "If this is an error, you can manually re-trigger the extraction or adjust the quotation."
            ) % reason
        )

    def _action_ai_extract_requirements(self):
        """
        Legacy / manual re-processing entry point (used by the UI Action menu).
        Reads the email body from the SO's chatter and re-runs AI extraction.
        Only adds lines if the order is still in draft/sent state.
        """
        from odoo.tools import html2plaintext
        for order in self:
            if order.state not in ('draft', 'sent'):
                _logger.info(
                    "⏭️ Skipping AI re-extraction for SO %s (state: %s)", order.name, order.state
                )
                continue

            message = order.message_ids.filtered(
                lambda m: m.message_type == 'email'
            )[:1]
            if not message:
                _logger.warning("No email message found in chatter for SO %s", order.name)
                order.message_post(
                    body=_("⚠️ AI (Manual Re-run): No email message found in chatter to extract from.")
                )
                continue

            email_text = html2plaintext(message.body or '')
            
            extracted_json = {}
            ai_lines = []
            ai_error = None

            if email_text.strip():
                try:
                    # Run Groq extraction
                    extracted_json = self._ai_extract_with_groq(email_text)
                    ai_lines = extracted_json.get('order_lines') or extracted_json.get('lines') or []
                    _logger.info(
                        "✅ [AI-First] AI returned %d line(s) for SO %s (manual re-run)",
                        len(ai_lines), order.name
                    )
                except Exception as e:
                    ai_error = str(e)
                    _logger.error("❌ [AI-First] AI call failed during manual re-run: %s", ai_error, exc_info=True)
            else:
                ai_error = "Empty email body"
                _logger.warning("⚠️ [AI-First] Empty email body — skipping AI extraction during manual re-run.")

            valid_lines = self._validate_ai_lines(ai_lines)

            if valid_lines:
                self._create_order_lines_from_ai(order, valid_lines)
            else:
                reason = ai_error or (
                    "AI extracted no recognizable product lines from the email."
                    if ai_lines else
                    "AI returned an empty response."
                )
                order.message_post(
                    body=_(
                        "⚠️ AI (Manual Re-run): "
                        "Failed to extract requirements automatically. Reason: %s"
                    ) % reason
                )

    def _fuzzy_find_product(self, product_name):
        """
        Multi-step fuzzy product matching.

        Step 1: Direct ilike match on full product name
        Step 2: All-token AND match (all keywords must appear in product name)
        Step 3: Best-token ranked match (most keyword overlaps wins)

        Handles variations like:
          "FRP Grating"  → "FRP Gratings"
          "FRP CLM"      → "FRP CLM Grating"
          "FRP Moulding" → "FRP Moulding"
        """
        # Step 1: Direct ilike match
        product = self.env['product.product'].search(
            [('name', 'ilike', product_name), ('sale_ok', '=', True)], limit=1
        )
        if product:
            _logger.info("🔍 [Fuzzy] Step 1 match: '%s' → '%s'", product_name, product.name)
            return product

        # Tokenize: split on spaces, filter very short tokens
        tokens = [t for t in product_name.upper().split() if len(t) > 1]
        if not tokens:
            return None

        # Step 2: All-token AND match
        domain = [('sale_ok', '=', True)]
        for token in tokens:
            domain.append(('name', 'ilike', token))
        product = self.env['product.product'].search(domain, limit=1)
        if product:
            _logger.info(
                "🔍 [Fuzzy] Step 2 all-token match: '%s' → '%s'", product_name, product.name
            )
            return product

        # Step 3: Best-token ranked match
        all_candidates = self.env['product.product'].search(
            [('sale_ok', '=', True), ('name', 'ilike', tokens[0])], limit=50
        )
        best_product = None
        best_score = 0
        for candidate in all_candidates:
            candidate_upper = candidate.name.upper()
            score = sum(1 for t in tokens if t in candidate_upper)
            if score > best_score:
                best_score = score
                best_product = candidate

        if best_product and best_score > 0:
            _logger.info(
                "🔍 [Fuzzy] Step 3 best-token match: '%s' → '%s' (score: %s/%s)",
                product_name, best_product.name, best_score, len(tokens)
            )
            return best_product

        return None

    def _ai_extract_with_groq(self, text):
        """
        Call Groq API and return validated JSON with 'lines'.
        Logs the full response for debugging. Returns {} on any failure.
        """
        import requests

        api_key = self.env['ir.config_parameter'].sudo().get_param('groq.api.key')
        if not api_key:
            _logger.error("❌ Groq API Key missing in System Parameters ('groq.api.key')")
            # Demo fallback for testing without an API key
            if any(kw in text.upper() for kw in ['FRP', 'GRATING', 'CLM', 'MOULDING']):
                _logger.info("🧪 Using demo fallback response (no API key configured)")
                return {
                    "lines": [
                        {"product": "FRP Gratings", "qty": 10, "length": 2000, "width": 1000}
                    ]
                }
            return {}

        url = "https://api.groq.com/openai/v1/chat/completions"

        prompt = f"""You are an order processing assistant for ECPL, a manufacturer of FRP products.
Convert the customer email below into a structured JSON object.

Known products (use these exact names where possible):
- FRP Gratings
- FRP CLM (Cable Ladder / Cable Management)
- FRP Moulding

Return ONLY a valid JSON object in this exact format:
{{
  "customer": "<extracted customer name>",
  "order_lines": [
    {{
      "product": "<product name>",
      "quantity": <number>,
      "length": <length in mm as a number, e.g. 2200>,
      "width": <width in mm as a number, e.g. 1000>,
      "unit_price": <unit price or 0 if not specified>
    }}
  ]
}}

Guidelines:
- Extract dimensions (like 2200*1000mm) into separate numeric 'length' and 'width' fields.
- Use 0 if length or width is not specified.
- Use 'quantity' and 'order_lines' as the key names.

Customer Email:
{text}
"""

        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}'
        }
        model = self.env['ir.config_parameter'].sudo().get_param('groq.model', default='llama-3.3-70b-versatile')
        payload = {
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "model": model,
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
        }

        try:
            _logger.info("🤖 Calling Groq API...")
            response = requests.post(url, headers=headers, json=payload, timeout=30)

            # Log raw response for debugging
            _logger.debug(
                "📡 Groq raw response [HTTP %s]: %s",
                response.status_code, response.text[:2000]
            )

            if response.status_code != 200:
                _logger.error(
                    "❌ Groq API Error %s: %s", response.status_code, response.text[:500]
                )
                return {}

            result = response.json()
            _logger.debug("📦 Groq full JSON: %s", json.dumps(result, indent=2)[:3000])

            # Navigate Groq response structure
            try:
                content_text = (
                    result
                    .get('choices', [{}])[0]
                    .get('message', {})
                    .get('content', '{}')
                )
            except (IndexError, KeyError, TypeError) as parse_err:
                _logger.error(
                    "❌ Failed to navigate Groq response structure: %s", parse_err
                )
                return {}

            _logger.info("📝 Groq extracted content: %s", content_text[:1000])

            # Parse JSON
            try:
                parsed = json.loads(content_text)
            except json.JSONDecodeError as json_err:
                _logger.error(
                    "❌ Groq returned invalid JSON: %s\nRaw: %s", json_err, content_text[:500]
                )
                return {}

            # Validate structure
            if not isinstance(parsed, dict):
                _logger.error(
                    "❌ Groq JSON is not a dict. Got: %s", type(parsed).__name__
                )
                return {}

            # Support both 'lines' and 'order_lines'
            lines_key = 'order_lines' if 'order_lines' in parsed else 'lines'
            
            if lines_key not in parsed:
                _logger.warning(
                    "⚠️ Groq JSON missing 'lines' or 'order_lines' key. Keys: %s", list(parsed.keys())
                )
                return {}

            if not isinstance(parsed[lines_key], list):
                _logger.error(
                    "❌ Groq '%s' is not a list. Got: %s", lines_key, type(parsed[lines_key]).__name__
                )
                return {}

            _logger.info(
                "✅ Groq extraction OK: %d line(s).", len(parsed[lines_key])
            )
            return parsed

        except requests.exceptions.Timeout:
            _logger.error("❌ Groq API request timed out (30s)")
        except requests.exceptions.ConnectionError as conn_err:
            _logger.error("❌ Groq API connection error: %s", conn_err)
        except Exception as e:
            _logger.error("❌ Groq integration exception: %s", str(e), exc_info=True)

        return {}


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.depends('product_id', 'product_uom_qty')
    def _compute_name(self):
        """
        Override to ensure dimensions (Length x Width) are always visible 
        in the Description column, even when other modules reset it.
        """
        super()._compute_name()
        for line in self:
            if line.length and line.width:
                dim_str = f"\nSize: {int(line.length)} X {int(line.width) } mm"
                if dim_str not in (line.name or ''):
                    line.name = (line.name or '') + dim_str
