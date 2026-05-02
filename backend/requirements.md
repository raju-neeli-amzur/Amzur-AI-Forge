Hi All,
Greetings!

As part of the ongoing AI Forge - Transformation training program, please find the list of required software and setup instructions below, These configurations must complete these configurations on your laptop by April 27, 2026  . These are necessary for the upcoming training modules starting on May 1, 2026.

Below are Steps to be followed:

STEP 1 – CREATE YOUR GITHUB ACCOUNT
Sign up at: https://github.com
Use your Amzur email (yourname@amzur.com)
Share your GitHub username with your mentor once created
STEP 2 – GET GITHUB COPILOT APPROVED
GitHub Copilot is the primary AI coding tool for all assignments. It is a paid subscription
Raise an approval request with your manager before purchasing
Once approved, sign up at: https://github.com/features/copilot
Activate it using the same GitHub account you created in Step 1
STEP 3 – INSTALL REQUIRED SOFTWARE
Install the following on your machine. Version references are from our ATG setup — install the same or higher.
Python 3.12.5 or higher
Node.js v20 LTS and npm 10+
Visual Studio Code 1.115.0 or higher
Git
STEP 4 – DATABASE SETUP (choose one)
Option A – Supabase / Or Similar (Recommended — no local install needed)
Sign up free at supabase.com using your GitHub account.
Free tier is sufficient for all projects.
Python adapter: pip install psycopg2-binary
Option B – PostgreSQL / MySQL / Oracle / Or Similar (Local install)
Windows : postgresql.org | Ubuntu/Linux : sudo apt install postgresql | macOS : brew install postgresql or Postgres.app
STEP 5 – VS CODE EXTENSIONS
Install the following inside VS Code (search in the Extensions panel):
  Required:
GitHub Copilot | GitHub Copilot Chat | Python (by Microsoft) | Pylance | ESLint | Prettier – Code Formatter | Tailwind CSS IntelliSense
  Recommended:
Thunder Client (API testing) or similar | GitLens or similar
STEP 6 – FRONTEND SCAFFOLD (React + Vite + Tailwind)
All projects use React with Vite and Tailwind CSS for the frontend. Run these commands to scaffold a new project:
npm create vite@latest my-app -- --template react
cd my-app
npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
STEP 8 – TEST YOUR LITELLM ACCESS
Amzur has an internal LiteLLM gateway — a centralized proxy that gives you access to AI models (GPT-4o, Gemini, embeddings, etc.) without needing individual API keys.
Your virtual key and the proxy endpoint will be shared separately
A test script (test_litellm_setup.py) is attached to this email and keep it handy
Once you receive your key, configure and run the test script to confirm access
Do NOT share your virtual key with anyone outside the team.
DEPLOYMENT OPTIONS
You can demonstrate your projects either locally or via free cloud platforms:
Local : Run frontend with npm run dev and backend with uvicorn main:app --reload or similar
Vercel (free) : Best for React frontend — connect your GitHub repo at vercel.com
Railway (free trial) : Best for FastAPI backend — connect your GitHub repo at railway.app
Render (free tier) : Alternative to Railway for backend hosting at render.com
IMPORTANT NOTES
Complete setup on your own before reaching out to your mentor
If you hit an issue, We can Google it first, check documentation, then reach out
When raising an issue with your mentor, always share the exact error message and the steps you followed
Please ensure these are installed on your system. If you require any assistance, please reach out to Siva or the IT Team.