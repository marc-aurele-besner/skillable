# Email discovery: finding what a product sends

Read the files that exist; skip the rest. The goal is a list of every email, what triggers it, and what it looks like today.

## Search the source

```bash
rg -n -g '!node_modules' -e 'sendMail' -e 'sendEmail' -e 'send_mail' -e 'emails\.send' -e 'deliver_(now|later)' -e 'subject:' .
rg -l -g '!node_modules' -e 'nodemailer' -e 'resend' -e 'postmark' -e 'sendgrid' -e 'mailgun' -e '@react-email' -e 'mjml' -e 'client-ses' .
rg --files -g '!node_modules' | rg -i '(e?mails?|mailers?|notifications?|newsletters?)/|\.mjml$'
```

## Where templates live, and how to render one

Use tools the project already has installed. Render to a file with sample data; do not run anything that sends.

| Stack | Look in | Render |
| --- | --- | --- |
| React Email | `emails/`, `react-email-starter/` | the project's `email export` script, or `render()` from its package |
| MJML | `*.mjml` | `mjml file.mjml -o file.html` |
| Handlebars, EJS, Liquid | `templates/`, `views/emails/` | the engine, with a small sample object |
| Rails | `app/views/*_mailer/`, `test/mailers/previews/` | the mailer preview |
| Django | `templates/**/email/`, `registration/password_reset_*` | `render_to_string` |
| Laravel | `resources/views/emails/`, `app/Mail/` | the Mailable's `render()` |
| Auth services (Supabase, Clerk, Auth0, Firebase, Cognito) | config files, `supabase/templates/` | often only in the dashboard, so ask for an export |
| Payment and email providers (Stripe, Mailchimp, Customer.io) | template ids in the code | dashboard only, so ask for the HTML or a screenshot |

If a template cannot be rendered, copy its markup and fill the tags by hand. Say so in the report. If only a screenshot exists, describe it in `board.json` under `current` and leave the file out.

## Emails people forget

- **Account**: verify address, reset, password changed, new device, email changed, account deleted
- **Team**: invite, invite accepted, role changed
- **Money**: receipt, failed payment, trial ending, plan changed, refund
- **Product**: first success, export ready, mention, weekly summary
- **Marketing**: launch, newsletter, win-back

An email the product should send but does not is a finding. List it; design it only if asked.

## What to note about each

- The trigger and who receives it
- Subject, sender name, and reply address
- The variables it is given, and any that can be empty
- Whether it has a text version
- Whether it looks like the product at all, or is a library's default

## Reading a provided email

A saved `.eml` or pasted HTML from a real inbox can hold a name, an address, tracking links, and one-time tokens. Replace the personal parts with sample data and remove links with tokens before it goes on the board. `email_board.py build` leaves out remote images, so nothing is requested from a tracking server when the board opens.
