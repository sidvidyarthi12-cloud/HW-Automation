# Homework Automation Hub

A simple local app for organizing assignments, due dates, instructions, rubrics, examples, and Google links in one place.

## What this app does

- lets you enter homework details even if some fields are missing
- saves your assignments locally
- generates help in the style you request
- supports a free built-in helper immediately
- can connect to Ollama for local AI on your Mac
- can connect to Gemini with a free-tier API key
- can read upcoming Google Calendar events after you connect your Google account

## Quick start

1. Open Terminal in this folder.
2. Create a virtual environment:

   python3 -m venv .venv

3. Activate it:

   source .venv/bin/activate

4. Install dependencies:

   pip install -r requirements.txt

5. Start the app:

   streamlit run app.py

6. Open the local address shown in Terminal.

## Easy macOS launch

You can also double-click the run_app.command file after giving it permission to run.

## What to give me

For the app to be most useful, prepare any of these:

- assignment title
- class name
- instructions
- rubric
- due date
- example response or teacher model
- links to Google Docs, Slides, Drive, or websites
- the writing style you want

Not all fields are required.

## How to get Google Calendar access

1. Go to the Google Cloud Console.
2. Create a new project.
3. Enable the Google Calendar API.
4. Go to APIs & Services, then Credentials.
5. Configure the OAuth consent screen.
6. Create an OAuth Client ID.
7. Choose Desktop App.
8. Download the JSON credentials file.
9. Open the app and upload that JSON in the Calendar + Integrations tab.
10. Click Connect Google Calendar and sign in.

## Free or cheap AI options

### Option 1: Built-in helper
- No API needed
- Works right away
- Best for planning, outlines, and structure

### Option 2: Ollama local
- Runs on your Mac
- No monthly fee
- Good for privacy

Install Ollama from the official Ollama website, then run a model like:

ollama pull llama3.1

After that, choose Ollama local in the app sidebar.

### Option 3: Gemini API
- Usually has a free tier
- Good for school prompts, rewrites, short answers, and outlines
- The app can save your key locally on your computer
- The app is not locked to one Gemini model; you can switch models anytime

To get a key:
1. Go to Google AI Studio.
2. Create an API key.
3. Paste it into the app sidebar.
4. Click the save button.

## Schoology note

Schoology access depends on your school. Some schools allow API access, while others do not.

If direct integration is blocked, you can still:
- paste assignment instructions manually
- paste rubric details
- add resource links
- use the app as your homework dashboard

## Files created by the app

- data/assignments.json stores your saved assignments locally
- credentials/google_client_secret.json stores your Google OAuth file after upload
- credentials/google_token.json stores your Google login token after authorization
