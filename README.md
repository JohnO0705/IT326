# TaskBuddy

TaskBuddy is an IT 326 desktop task manager built with Tkinter, FastAPI, and SQLite. Each account has its own tasks, subtasks, and reminders. Data stays on the computer in `data/taskbuddy-demo.db`; no separate database setup is required.

## Run on Windows

1. Install Python with Tkinter. Python 3.12 is recommended.
2. Extract or clone the project, then double-click `StartDemo.bat`. The launcher sets up a virtual environment, installs dependencies, and starts the app and its local backend. Internet access is required for the package install.
3. Create a TaskBuddy account and sign in.

## Features

- Create and manage tasks and subtasks. Pin, hide, search, filter, and sort tasks.
- Restore recently deleted tasks within seven days, or clear them permanently.
- Manage your account, recover your password with a security question, and export tasks to JSON.
- Save reminders on tasks or subtasks. Email delivery is available with the setup below.

## Email reminders

You can save reminders without email setup. To send them, configure one sender account for this installation:

1. Copy `.env.example` to `.env`. Set the `TASKBUDDY_SMTP_` fields for the sender's mail provider.
2. For Gmail, use `smtp.gmail.com`, port `587`, STARTTLS `true`, and SSL `false`. Set `TASKBUDDY_SMTP_USERNAME` and `TASKBUDDY_SMTP_FROM` to the sender's Gmail address. With 2-Step Verification enabled, create a [Google App Password](https://support.google.com/accounts/answer/185833) and supply it through the `TASKBUDDY_SMTP_PASSWORD` environment variable. You can put it in `.env` instead if the project folder is not synced or shared. Never commit `.env` or credentials.
3. Restart TaskBuddy and set a reminder on an unfinished task. The recipient defaults to the signed-in TaskBuddy account's email and can be edited. Keep TaskBuddy open for delivery; the backend checks for due reminders about every 30 seconds by default.

## Tests

From the project folder, after running the launcher once:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```
