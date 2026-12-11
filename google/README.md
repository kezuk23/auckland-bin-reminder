# Google setup

Use a Google account you control. GitHub still runs the Thursday workflow. The optional Google service fetches the configured household page and sends mail to one fixed recipient. A live test is required because Council may also decline requests from Google.

1. Create a standalone project at https://script.google.com/home/projects/create and replace the editor contents with Code.gs from this folder. Save it.
2. Under Project Settings → Script properties add COUNCIL_URL (the same address-specific page as the GitHub secret) and RECIPIENT (your email).
3. In the editor select setup and click Run. Approve the external-request and send-mail permissions. This creates a random KEY under Script properties.
4. Select Deploy → New deployment → Web app. Choose Execute as **Me** and access **Anyone**, then deploy. The handler requires KEY for every operation and the recipient is fixed in Script properties. If your account disallows this deployment, stop here.
5. In GitHub Settings → Secrets and variables → Actions create the secret GOOGLE_BRIDGE. Its value is the deployment URL ending in /exec, a # character, and KEY, all on one line. Keep the key private.
6. Run Bin reminders with mode test-reminder. It reads the current Council page, renders a preview for the most recent Thursday, and sends a labelled email. Confirm the run succeeds and the preview arrives. A failed lookup stops before mail is sent. An ambiguous delivery leaves a pending preview record; check the inbox before retrying.

When GOOGLE_BRIDGE is configured, SMTP credentials are unused. To disable the bridge, remove the secret and archive the web deployment.
