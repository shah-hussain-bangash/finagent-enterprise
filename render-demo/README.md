# FinAgent synthetic interface preview

This standalone static demo reuses the FinAgent workspace interface and synthetic examples.
It has no API, database, authentication, worker, live AI, financial integrations or saved actions.
Links to connected portal views are disabled and show an explanatory notice. This is a portfolio
preview, not the end-to-end investigation system or a production financial application. The entry
page uses the project's sign-in design with public sample credentials checked only in the browser.
They are not real authentication and do not protect portal or workspace routes. Do not use real
passwords. Visitors then see the portal overview and can open the workspace preview.

Build locally with `npm ci` followed by `npm run build`; the static output is in `out/`.
The repository's `render.yaml` describes a Render static site on the free tier. Static hosting
is subject to Render's included build and bandwidth limits. Do not enter real customer information.
