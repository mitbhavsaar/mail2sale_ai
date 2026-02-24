# Simulation Script: Test AI Email Automation
# Note: This is designed to be run in an Odoo environment (e.g., via odoo-bin shell)

def test_simulation(env):
    print("--- Starting AI Email Simulation ---")
    
    # 1. Create a dummy partner if not exists
    partner = env['res.partner'].search([('email', '=', 'test_customer@example.com')], limit=1)
    if not partner:
        partner = env['res.partner'].create({
            'name': 'Test AI Customer',
            'email': 'test_customer@example.com'
        })
    
    # 2. Create a Sale Order (Simulate creation via Alias)
    so = env['sale.order'].create({
        'partner_id': partner.id,
    })
    print(f"Created Sale Order: {so.name}")

    # 3. Simulate an incoming email message linked to this SO
    # This imitates the behavior of the mail gateway
    email_body = """
    Hello,
    I need 10 sheets of FRP Gratings.
    Dimensions: 2000mm x 1000mm.
    
    Thanks!
    """
    
    message = so.message_post(
        body=email_body,
        message_type='email',
        subtype_xmlid='mail.mt_comment',
        partner_ids=[partner.id]
    )
    print(f"Posted mock email message to SO chatter.")

    # 4. Trigger the AI extraction method manually for verification
    print("Executing AI Extraction logic...")
    so._action_ai_extract_requirements()
    
    # 5. Verify results
    if so.order_line:
        for line in so.order_line:
            print(f"SUCCESS: Created Line - {line.product_id.name} | Qty: {line.product_uom_qty} | {line.x_length}x{line.x_width}")
    else:
        print("FAILED: No order lines created.")
