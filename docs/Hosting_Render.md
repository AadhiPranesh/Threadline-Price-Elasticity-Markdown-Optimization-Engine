# Hosting on Render

Two services from the same GitHub repository and the same Dockerfile. No data files or keys are needed.

## Before you start
- The code is on GitHub, branch `main`.
- You create the Render account yourself. Its free tier does not ask for a card at the time of writing.

## Service 1: website and API
1. Sign in at https://render.com with GitHub and allow access to this repository only.
2. **New > Web Service**, then pick the repository.
3. Settings:
   - Name: `threadline`
   - Language: **Docker**
   - Branch: `main`
   - Instance type: **Free**
   - Health check path: `/health`
4. Leave the Docker command empty. The Dockerfile starts the API and uses Render's `PORT`.
5. **Deploy**. When it shows Live, open:
   - `https://<your-name>.onrender.com/` (website)
   - `https://<your-name>.onrender.com/docs` (API)

## AI model for the agent (optional)
Create a free key at https://console.groq.com. In service 1 open **Environment**, add `GROQ_API_KEY` and paste the key there
only. Never put it in GitHub or in a chat. Without it the agent uses fixed rules.

## Service 2: Streamlit dashboard
1. **New > Web Service**, same repository, Language **Docker**, Free.
2. Name: `threadline-dashboard`
3. Docker command:
   ```
   sh -c 'streamlit run dashboard/app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true'
   ```
4. Environment variable: `API_URL` = the address of service 1, without a slash at the end.
5. **Deploy** and open its address.

## Check after deploying
- `/health` shows `{"status":"ok"}`.
- The website shows the clothes rail and the plan numbers.
- The Ask page answers "What if Topwear gets 10% off?".
- The dashboard shows a recommended plan.

## Free tier limits
- A service sleeps after 15 minutes without visitors and takes about a minute to wake. Open both links a few minutes before a demo.
- 750 free instance hours a month for the whole workspace.
- Memory used locally: about 85 MB (API) and 125 MB (dashboard).

## If it fails
Open the service's **Logs** tab and copy the last lines.

Sources: [sleep and hours](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts),
[free tier](https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026),
[health checks](https://render.com/docs/health-checks),
[Docker command](https://render.com/docs/blueprint-spec). Check https://render.com/docs/free for current limits.
