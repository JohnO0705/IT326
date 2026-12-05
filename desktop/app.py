from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
import json
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from urllib.parse import urlsplit

from desktop.api_client import ApiClient, ApiError
from desktop.checklist import ChecklistTheme, ScrollPanel, TaskChecklist, checklist_icons, draw_path
from desktop.task_dates import TASK_DATES_PATH, TaskDates, parse_due_date

BACKGROUND = "#faf3e9"
WHITE = "#ffffff"
INK = "#322735"
MUTED = "#695a6c"
PLUM = "#653961"
LAVENDER = "#ede2f5"
PEACH = "#f7d3bd"
PEACH_TINT = "#fbebdf"
SUBTASK_BACKGROUND = "#f3edf7"
EDGE = "#e8dbd6"
FIELD = "#fdfaf8"
FIELD_EDGE = "#cdbdca"
ERROR = "#b42318"

SORT_OPTIONS = {"Newest first": "newest", "Oldest first": "oldest",
                "Title A-Z": "title_asc", "Title Z-A": "title_desc"}
STATUS_OPTIONS = {"All statuses": "all", "Incomplete": "open", "Completed": "completed"}
VIEW_TITLES = {"active": "My tasks", "hidden": "Hidden tasks", "deleted": "Recently deleted"}


@dataclass(frozen=True)
class AdminTestAccount:
    user_id: int
    username: str
    password: str = field(repr=False)


class AuthField(ttk.Frame):
    def __init__(self, parent: ttk.Frame, label: str, *, password: bool = False, rule: str = "") -> None:
        super().__init__(parent, style="AuthCard.TFrame")
        self.rule = rule
        self.error = ""
        self.on_edit: Callable[[], None] | None = None
        ttk.Label(self, text=label, style="AuthField.TLabel").pack(anchor="w")
        self.entry = ttk.Entry(self, style="Auth.TEntry", width=1, show="*" if password else "")
        self.entry.pack(fill="x", pady=(4, 0))
        if rule:
            self.feedback = ttk.Label(self, style="AuthHint.TLabel", wraplength=303)
            self.feedback.pack(anchor="w", pady=(3, 0))
            self.entry.bind("<FocusIn>", self.refresh_feedback)
            self.entry.bind("<FocusOut>", self.refresh_feedback)
            self.entry.configure(validate="key", validatecommand=self.entry.register(self.edited))

    def refresh_feedback(self, event: tk.Event | None = None) -> None:
        focused = event.type == tk.EventType.FocusIn if event else self.entry == self.focus_get()
        text = self.error or (self.rule if focused else "")
        self.feedback.configure(text=text, style="AuthError.TLabel" if self.error else "AuthHint.TLabel")

    def set_error(self, message: str) -> None:
        self.error = message
        self.entry.state(["invalid"] if message else ["!invalid"])
        self.refresh_feedback()

    def clear_error(self) -> None:
        if self.error:
            self.set_error("")

    def edited(self) -> bool:
        self.clear_error()
        if self.on_edit:
            self.on_edit()
        return True


def planner_illustration(parent: ttk.Frame, title_font: str) -> tk.Canvas:
    art = tk.Canvas(parent, width=236, height=246, background=BACKGROUND, highlightthickness=0)
    art.create_oval(10, 34, 221, 230, fill=LAVENDER, outline="")
    art.create_polygon(64, 48, 203, 65, 186, 216, 48, 198, fill=PEACH, outline="")
    art.create_polygon(47, 57, 176, 44, 190, 199, 59, 212, fill="#d7c0df", outline="")
    art.create_polygon(40, 50, 169, 38, 183, 193, 52, 205, fill=WHITE, outline=PLUM, width=1.5)
    art.create_polygon(80, 37, 129, 33, 131, 55, 82, 59, fill=PEACH, outline="")
    art.create_text(65, 76, text="Today", anchor="w", font=(title_font, 18, "bold"), fill=INK)
    for n, y in enumerate((105, 133, 161)):
        box_fill = LAVENDER if n < 2 else WHITE
        art.create_rectangle(67, y, 80, y + 13, fill=box_fill, outline="#8b638e")
        if n < 2:
            art.create_line(70, y + 6, 73, y + 9, 79, y + 2, fill=PLUM, width=2,
                            capstyle="round", joinstyle="round")
        art.create_line(91, y + 6, 147 - (n % 2) * 15, y + 6, fill="#cdb7d5", width=3, capstyle="round")
    art.create_oval(169, 158, 216, 205, fill=PEACH, outline=PLUM, width=1.5)
    art.create_line(181, 181, 190, 190, 204, 173, fill=PLUM, width=3, capstyle="round", joinstyle="round")
    art.create_polygon(204, 37, 208, 47, 218, 50, 208, 53, 204, 63, 201, 53, 191, 50, 201, 47,
                       fill="#a776a9", outline="")
    art.create_oval(20, 180, 28, 188, fill="#e5a990", outline="")
    art.create_oval(183, 225, 190, 232, fill="#bc97c4", outline="")
    return art


def is_local_backend(api_url: str) -> bool:
    return urlsplit(api_url).hostname in {"127.0.0.1", "localhost", "::1"}


def local_demo_credentials(api_url: str) -> tuple[str, str] | None:
    if not is_local_backend(api_url):
        return None
    username = os.getenv("TASKBUDDY_DEMO_USERNAME", "").strip()
    password = os.getenv("TASKBUDDY_DEMO_PASSWORD", "")
    return (username, password) if username and password else None


def readable_date(value: str | None) -> str:
    if not value:
        return ""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().strftime("%b %d, %Y %I:%M %p")


def dialog_body(dialog: tk.Toplevel, app: "TaskBuddyApp", title: str,
                width: int, height: int, *, details: bool = False) -> ttk.Frame:
    dialog.app = app
    dialog.title(title)
    dialog.configure(background=WHITE if details else BACKGROUND)
    left = max(0, app.winfo_rootx() + (app.winfo_width() - width) // 2)
    top = max(0, app.winfo_rooty() + (app.winfo_height() - height) // 2)
    dialog.geometry(f"{width}x{height}+{left}+{top}")
    dialog.minsize(width - 50, height - 60)
    dialog.transient(app)
    dialog.grab_set()
    dialog.protocol("WM_DELETE_WINDOW", dialog.close)
    dialog.bind("<Escape>", lambda event: dialog.close())
    frame = ttk.Frame(dialog, padding=22, style="Card.TFrame" if details else "TFrame")
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=title.upper() if details else title,
              style="TaskKicker.TLabel" if details else "DialogTitle.TLabel").pack(anchor="w", pady=(0, 12 if details else 14))
    if not details:
        dialog.error_var = tk.StringVar(dialog)
        dialog.buttons = []
    return frame


def entry_field(parent: ttk.Frame, label: str, value: str = "",
                password: bool = False) -> ttk.Entry:
    ttk.Label(parent, text=label).pack(anchor="w")
    entry = ttk.Entry(parent, show="*" if password else "")
    entry.pack(fill="x", pady=(4, 9))
    entry.insert(0, value)
    return entry


def submit_dialog(dialog: tk.Toplevel, action: Callable[[], object],
                  on_success: Callable, message: str) -> None:
    dialog.error_var.set("")
    for button in dialog.buttons:
        button.state(["disabled"])

    def failed(error):
        if dialog.winfo_exists():
            for button in dialog.buttons:
                button.state(["!disabled"])
            dialog.error_var.set(str(error))

    if not dialog.app.submit(action, on_success, message, failed):
        for button in dialog.buttons:
            button.state(["!disabled"])


class HiddenTasksDialog(tk.Toplevel):
    def __init__(self, app: "TaskBuddyApp") -> None:
        super().__init__(app)
        frame = dialog_body(self, app, "Unlock Hidden Tasks", 470, 305)
        self.minsize(420, 290)
        ttk.Label(frame, text="Enter your TaskBuddy password to open Hidden Tasks.",
                  style="DialogHint.TLabel", wraplength=372).pack(anchor="w", pady=(0, 12))
        self.password_entry = entry_field(frame, "Password", password=True)
        ttk.Label(frame, textvariable=self.error_var, style="Error.TLabel", wraplength=372).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(side="bottom", anchor="e")
        ttk.Button(row, text="Cancel", style="Soft.TButton", command=self.close).pack(side="left", padx=(0, 8))
        self.unlock_button = ttk.Button(row, text="Unlock", style="Primary.TButton", command=self.unlock)
        self.unlock_button.pack(side="left")
        self.bind("<Return>", lambda event: self.unlock())
        self.password_entry.focus_set()

    def close(self) -> None:
        self.app.dialog = None
        self.destroy()

    def unlock(self) -> None:
        if self.app.busy:
            return
        password = self.password_entry.get()
        if not password:
            self.error_var.set("Enter your password.")
            self.password_entry.focus_set()
            return
        self.password_entry.delete(0, "end")
        self.error_var.set("")
        self.unlock_button.state(["disabled"])
        previous_status = self.app.status_var.get()

        def unlocked(token):
            self.app.status_var.set(previous_status)
            if self.winfo_exists():
                self.close()
                self.app.api.hidden_tasks_token = token
                self.app.switch_view("hidden")

        def failed(error):
            self.app.status_var.set(previous_status)
            if self.winfo_exists():
                self.unlock_button.state(["!disabled"])
                self.error_var.set(str(error))
                self.password_entry.focus_set()

        if not self.app.submit(lambda: self.app.api.unlock_hidden_tasks(password), unlocked, "Checking password...", failed):
            self.unlock_button.state(["!disabled"])


class TaskDialog(tk.Toplevel):
    def __init__(self, app: "TaskBuddyApp", item: dict | None = None,
                 parent_task: dict | None = None) -> None:
        super().__init__(app)
        self.item: dict | None = item
        self.kind: str = "subtask" if parent_task is not None else "task"
        self.parentTaskId: int | None = parent_task["task_id"] if parent_task else None
        title = ("Edit " if item else "Add ") + self.kind
        frame = dialog_body(self, app, title, 620, 560)
        self.title_entry, self.title_error = self.entry_with_feedback(frame, "Title", item["title"] if item else "")
        self.title_var = tk.StringVar(self, value=self.title_entry.get())
        self.title_entry.configure(textvariable=self.title_var)
        self.due_entry = None
        if self.kind == "task":
            self.due_entry, self.due_error = self.entry_with_feedback(
                frame, "Due date (MM/DD/YYYY, optional)", app.task_dates.display(item) if item else "",
                hint="Example: 12/06/2026",
            )
        ttk.Label(frame, text="Description (optional)").pack(anchor="w")
        self.description = tk.Text(frame, wrap="word", font=(app.ui_font, 11), height=2,
                                   relief="flat", borderwidth=0, padx=10, pady=8, background=FIELD,
                                   foreground=INK, insertbackground=INK, selectbackground=LAVENDER,
                                   selectforeground=PLUM, highlightthickness=1,
                                   highlightbackground=FIELD_EDGE, highlightcolor=PLUM)
        self.description.pack(fill="both", expand=True, pady=(5, 10))
        if item:
            self.description.insert("1.0", item.get("description", ""))
        self.order_var = tk.IntVar(self, value=(item["order_position"] + 1) if item and parent_task else
                                  len(parent_task.get("subtasks", [])) + 1 if parent_task else 1)
        if parent_task:
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=(0, 10))
            ttk.Label(row, text="Position").pack(side="left")
            ttk.Spinbox(row, from_=1, to=10001, textvariable=self.order_var, width=7).pack(side="left", padx=10)
        ttk.Label(frame, textvariable=self.error_var, style="Error.TLabel", wraplength=565).pack(anchor="w", pady=(0, 8))
        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", anchor="e", before=self.description)
        self.cancel_button = ttk.Button(buttons, text="Cancel", style="Soft.TButton", command=self.close)
        self.cancel_button.pack(side="left", padx=(0, 8))
        self.save_button = ttk.Button(buttons, text="Save", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="left")
        self.buttons = [self.cancel_button, self.save_button]
        self.bind("<Control-Return>", lambda event: self.save())
        self.title_entry.focus_set()

    @staticmethod
    def entry_with_feedback(parent: ttk.Frame, label: str, value: str, *,
                            hint: str = "") -> tuple[ttk.Entry, ttk.Label]:
        group = ttk.Frame(parent)
        group.pack(fill="x", pady=(0, 9))
        entry = entry_field(group, label, value)
        entry.pack_configure(pady=(4, 0))
        error = ttk.Label(group, style="Error.TLabel", wraplength=520)
        if hint:
            ttk.Label(group, text=hint, style="DialogHint.TLabel").pack(anchor="w", pady=(3, 0))
        return entry, error

    @staticmethod
    def show_field_error(entry: ttk.Entry, label: ttk.Label, message: str) -> None:
        label.configure(text=message)
        if message:
            label.pack(after=entry, anchor="w", pady=(3, 0))
        else:
            label.pack_forget()

    def close(self) -> None:
        if not self.app.busy:
            self.app.dialog = None
            self.destroy()

    def save(self) -> None:
        if self.app.busy:
            return
        self.error_var.set("")
        title = self.title_var.get().strip()
        description = self.description.get("1.0", "end-1c")
        title_error = ""
        if not title:
            title_error = "Enter a title."
        elif len(title) > 200:
            title_error = "Use 200 characters or fewer."
        self.show_field_error(self.title_entry, self.title_error, title_error)
        due = ""
        due_error = ""
        if self.due_entry is not None:
            try:
                due = parse_due_date(self.due_entry.get().strip())
            except ValueError:
                due_error = "Enter a due date as MM/DD/YYYY, or leave it blank."
            self.show_field_error(self.due_entry, self.due_error, due_error)
        if title_error or due_error:
            (self.title_entry if title_error else self.due_entry).focus_set()
            return
        if len(description) > 10000:
            self.error_var.set("Use 10,000 characters or fewer for the description.")
            return
        details = {"title": title, "description": description}
        if self.kind == "subtask":
            try:
                position = self.order_var.get()
            except (tk.TclError, ValueError):
                position = 0
            if not 1 <= position <= 10001:
                self.error_var.set("Choose a position of 1 or greater.")
                return
            details["order_position"] = position - 1
            if self.item:
                action = lambda: self.app.api.update_subtask(self.item["subtask_id"], details)
            else:
                action = lambda: self.app.api.create_subtask(self.parentTaskId, details)
        elif self.item:
            action = lambda: self.app.api.update_task(self.item["task_id"], details)
        else:
            action = lambda: self.app.api.create_task(title, description)

        def saved(result):
            message = "Saved."
            if self.kind == "task":
                try:
                    self.app.task_dates.save(result, due)
                except (OSError, ValueError):
                    message = "Task saved. The due date could not be saved on this computer."
            elif not self.item:
                self.app.checklist.expanded.add(self.parentTaskId)
            self.app.dialog = None
            self.destroy()
            self.app.load_tasks(message)

        submit_dialog(self, action, saved, "Saving...")


class TaskDetailsDialog(tk.Toplevel):
    def __init__(self, app: "TaskBuddyApp", item: dict, parent: dict | None = None) -> None:
        super().__init__(app)
        is_task = parent is None
        task = item if is_task else parent
        deleted = task["is_deleted"]
        frame = dialog_body(self, app, "Task details" if is_task else "Subtask details", 630, 510, details=True)
        footer = ttk.Frame(frame, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(13, 0))
        tk.Frame(frame, height=1, background=EDGE).pack(side="bottom", fill="x", pady=(10, 0))
        content = ScrollPanel(frame, background=WHITE, body_style="Card.TFrame")
        content.pack(fill="both", expand=True)
        body = content.body

        def text(value: str, style: str, spacing=(0, 0)) -> None:
            label = ttk.Label(body, text=value, style=style, width=1, justify="left")
            label.pack(fill="x", pady=spacing)
            content.wrap_label(label)

        text(item["title"], "TaskDetailsTitle.TLabel")
        badges = ttk.Frame(body, style="Card.TFrame")
        badges.pack(fill="x", pady=(9, 17))
        if is_task:
            ttk.Label(badges, text=app.task_dates.label(task), style="TaskDue.TLabel").pack(side="left", padx=(0, 7))
        status = "Deleted" if deleted else "Completed" if item["is_completed"] else "In progress"
        ttk.Label(badges, text=status, style="TaskStatus.TLabel").pack(side="left")
        if not is_task:
            text("Part of " + task["title"], "TaskDetailsText.TLabel", (0, 12))
        text("Description", "TaskDetailsSection.TLabel", (0, 4))
        text(item["description"] or "No description.", "TaskDetailsText.TLabel")
        tk.Frame(body, height=1, background=EDGE).pack(fill="x", pady=14)
        text("Reminder", "TaskDetailsSection.TLabel", (0, 4))
        reminder = item.get("reminder")
        if reminder:
            text("Scheduled for " + readable_date(reminder["reminder_date"]), "TaskDetailsText.TLabel")
            text("Email to " + reminder["email"], "TaskDetailsText.TLabel", (3, 0))
            if reminder.get("sent_at"):
                text("Sent " + readable_date(reminder["sent_at"]), "TaskDetailsText.TLabel", (3, 0))
        else:
            text("No reminder set.", "TaskDetailsText.TLabel")
        if is_task:
            date_label = ("Restore by " + readable_date(task["expires_at"]) if deleted and task.get("expires_at")
                          else "Created " + readable_date(task["created_at"]))
            text(date_label, "Muted.TLabel", (13, 3))
        content.track_children(body)
        self.bind("<Prior>", lambda event: content.page(-1))
        self.bind("<Next>", lambda event: content.page(1))

        def handoff(action: Callable[[], None]) -> Callable[[], None]:
            def run() -> None:
                if not app.busy:
                    self.close()
                    action()
            return run

        def button(label: str, action: Callable[[], None], *, left: bool = False, primary: bool = False) -> ttk.Button:
            control = ttk.Button(footer, text=label, command=action, width=0, cursor="hand2",
                                 style="Primary.TButton" if primary else "AuthLink.TButton")
            control.pack(side="left" if left else "right", padx=(0, 7) if left else (7, 0))
            return control

        if not deleted:
            if is_task:
                button("Add subtask", handoff(lambda: app.add_subtask(task)), left=True)
            button("Edit reminder" if reminder else "Set reminder",
                   handoff(lambda: app.manage_reminder(item, "task" if is_task else "subtask")), left=True)
            button("Edit task" if is_task else "Edit subtask",
                   handoff(lambda: app.edit_task(task) if is_task else app.edit_subtask(item, task)), primary=True)
        elif is_task:
            button("Restore", handoff(lambda: app.restore_task(task)), primary=True)
        button("Close", self.close).focus_set()

    def close(self) -> None:
        self.app.dialog = None
        self.destroy()


class AccountDialog(tk.Toplevel):
    def __init__(self, app: "TaskBuddyApp") -> None:
        super().__init__(app)
        self.account = app.user
        frame = dialog_body(self, app, "Account settings", 620, 750)
        self.username = entry_field(frame, "Username", self.account["username"])
        self.email = entry_field(frame, "Email", self.account["email"])
        self.current_password = entry_field(frame, "Current password (required)", password=True)
        self.new_password = entry_field(frame, "New password (optional)", password=True)
        self.confirm_password = entry_field(frame, "Confirm new password", password=True)
        ttk.Label(frame, text="Leave the recovery fields blank to keep your current question.",
                  style="DialogHint.TLabel", wraplength=565).pack(anchor="w", pady=(2, 8))
        self.question = entry_field(frame, "Recovery question (optional)")
        self.answer = entry_field(frame, "Recovery answer (optional)", password=True)
        ttk.Label(frame, textvariable=self.error_var, style="Error.TLabel", wraplength=565).pack(anchor="w", pady=(2, 8))
        row = ttk.Frame(frame)
        row.pack(fill="x", side="bottom")
        delete = ttk.Button(row, text="Delete account", style="Peach.TButton", command=self.delete_account)
        delete.pack(side="left")
        cancel = ttk.Button(row, text="Cancel", style="Soft.TButton", command=self.close)
        cancel.pack(side="right", padx=(8, 0))
        save = ttk.Button(row, text="Save changes", style="Primary.TButton", command=self.save)
        save.pack(side="right")
        self.buttons = [delete, cancel, save]

    def close(self) -> None:
        if not self.app.busy:
            self.app.dialog = None
            self.destroy()

    def save(self) -> None:
        if self.app.busy:
            return
        password = self.current_password.get()
        if not password:
            self.error_var.set("Enter your current password.")
            return
        details = {"username": self.username.get().strip(), "email": self.email.get().strip(),
                   "current_password": password}
        new = self.new_password.get()
        if new or self.confirm_password.get():
            if new != self.confirm_password.get():
                self.error_var.set("The new passwords do not match.")
                return
            details["new_password"] = new
        question, answer = self.question.get().strip(), self.answer.get().strip()
        if question or answer:
            if not question or not answer:
                self.error_var.set("Enter both a recovery question and its answer.")
                return
            details.update(security_question=question, security_answer=answer)

        def saved(user):
            self.app.user = user
            self.app.update_admin_test_credentials(user["user_id"], user["username"], new)
            self.app.account_name_var.set("Signed in as\n" + user["username"])
            self.app.dialog = None
            self.destroy()
            if new and self.app.view == "hidden":
                self.app.switch_view("active")
            else:
                self.app.status_var.set("Account updated.")

        submit_dialog(self, lambda: self.app.api.edit_account(details), saved, "Updating account...")

    def delete_account(self) -> None:
        if self.app.busy:
            return
        password = self.current_password.get()
        if not password:
            self.error_var.set("Enter your current password to delete your account.")
            return
        if not messagebox.askyesno("Delete account", "Permanently delete your account and all its tasks, subtasks and reminders?\nThis cannot be undone.", parent=self):
            return

        def deleted(result):
            account = self.app.admin_test_account
            message = "Your account was deleted."
            if account and account.user_id == self.account["user_id"]:
                self.app.admin_test_account = None
                message += " Restart TaskBuddy for a fresh test account."
            self.app.dialog = None
            self.destroy()
            self.app.show_login(message=message)

        submit_dialog(self, lambda: self.app.api.delete_account(password), deleted, "Deleting account...")


class ReminderDialog(tk.Toplevel):
    def __init__(self, app: "TaskBuddyApp", item: dict, item_type: str = "task") -> None:
        super().__init__(app)
        self.itemId: int = item["task_id"] if item_type == "task" else item["subtask_id"]
        self.itemType: str = item_type
        self.reminder: dict | None = item.get("reminder")
        frame = dialog_body(self, app, "Edit reminder" if self.reminder else "Set reminder", 620, 490)
        ttk.Label(frame, text=item["title"], wraplength=565).pack(anchor="w", pady=(0, 12))
        date = datetime.fromisoformat(self.reminder["reminder_date"].replace("Z", "+00:00")).astimezone() if self.reminder else datetime.now().astimezone() + timedelta(hours=1)
        self.date_entry = entry_field(frame, "Local date and time (YYYY-MM-DD HH:MM)", date.strftime("%Y-%m-%d %H:%M"))
        self.email_entry = entry_field(frame, "Send reminder to", self.reminder["email"] if self.reminder else app.user["email"])
        text = "Email reminders are sent while the backend is running."
        if not app.email_reminders_enabled:
            text = "Reminders are saved in TaskBuddy. To send them by email, follow the email setup in the README."
        if self.reminder and self.reminder.get("sent_at"):
            text += "\nLast sent: " + readable_date(self.reminder["sent_at"]) + ". Choose a new time to send it again."
        ttk.Label(frame, text=text, style="DialogHint.TLabel", wraplength=565).pack(anchor="w", pady=(6, 12))
        ttk.Label(frame, textvariable=self.error_var, style="Error.TLabel", wraplength=565).pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(frame)
        row.pack(fill="x", side="bottom")
        if self.reminder:
            delete = ttk.Button(row, text="Delete reminder", style="Peach.TButton", command=self.delete_reminder)
            delete.pack(side="left")
            self.buttons.append(delete)
        cancel = ttk.Button(row, text="Cancel", style="Soft.TButton", command=self.close)
        cancel.pack(side="right", padx=(8, 0))
        save = ttk.Button(row, text="Save reminder", style="Primary.TButton", command=self.save)
        save.pack(side="right")
        self.buttons += [cancel, save]

    def close(self) -> None:
        if not self.app.busy:
            self.app.dialog = None
            self.destroy()

    def _finish(self, message: str) -> None:
        self.app.dialog = None
        self.destroy()
        self.app.load_tasks(message)

    def save(self) -> None:
        if self.app.busy:
            return
        try:
            date = datetime.strptime(self.date_entry.get().strip(), "%Y-%m-%d %H:%M").astimezone()
        except ValueError:
            self.error_var.set("Use YYYY-MM-DD HH:MM, for example 2026-12-15 14:30.")
            return
        if date <= datetime.now().astimezone():
            self.error_var.set("Choose a future date and time.")
            return
        details = {"reminder_date": date.astimezone(timezone.utc).isoformat(),
                   "email": self.email_entry.get().strip()}
        if self.reminder:
            action = lambda: self.app.api.update_reminder(self.reminder["reminder_id"], details)
        else:
            action = lambda: self.app.api.set_reminder(self.itemType, self.itemId, details)
        submit_dialog(self, action, lambda result: self._finish("Reminder saved."), "Saving reminder...")

    def delete_reminder(self) -> None:
        if self.app.busy or not self.reminder:
            return
        if messagebox.askyesno("Delete reminder", "Delete this scheduled reminder?", parent=self):
            reminder_id = self.reminder["reminder_id"]
            submit_dialog(self, lambda: self.app.api.delete_reminder(reminder_id),
                          lambda result: self._finish("Reminder deleted."), "Deleting reminder...")


class TaskBuddyApp(tk.Tk):
    def __init__(self, api_url: str, *, admin_test_account: AdminTestAccount | None = None) -> None:
        super().__init__()
        self.api = ApiClient(api_url)
        self.admin_mode = admin_test_account is not None and is_local_backend(self.api.base_url)
        self.admin_test_account = admin_test_account if self.admin_mode else None
        self.task_dates = TaskDates(None if self.admin_mode else TASK_DATES_PATH)
        self.demo_credentials = None if self.admin_mode else local_demo_credentials(self.api.base_url)
        self.title("TaskBuddy - Admin test mode" if self.admin_mode else "TaskBuddy")
        self.geometry("1240x860")
        self.minsize(1060, 740)
        self.configure(background=BACKGROUND)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.results: queue.Queue = queue.Queue()
        self.generation: int = 0
        self.busy: bool = False
        self.closing: bool = False
        self.user: dict | None = None
        self.dialog: tk.Toplevel | None = None
        self.tasks_by_id: dict[int, dict] = {}
        self.checklist: TaskChecklist | None = None
        self.view: str = "active"
        self.server_description: str = "Checking connection..."
        self.email_reminders_enabled = False
        self.search_timer: str | None = None
        self.action_widgets: list[ttk.Widget] = []
        self.shell: ttk.Frame | None = None
        self.configure_styles()
        self.poll_timer = self.after(70, self.drain_results)
        self.show_login()

    def configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        families = set(tkfont.families(self))
        default = tkfont.nametofont("TkDefaultFont", root=self).actual("family")
        family = "Segoe UI" if "Segoe UI" in families else default
        self.ui_font = family
        self.planner_title_font = next((face for face in ("Georgia", "Liberation Serif") if face in families), family)
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Card.TFrame", background=WHITE)
        style.configure("TLabel", background=BACKGROUND, foreground=INK, font=(family, 11))
        style.configure("Card.TLabel", background=WHITE, foreground=INK)
        style.configure("Muted.TLabel", background=WHITE, foreground=MUTED, font=(family, 10))
        style.configure("Footer.TLabel", background=BACKGROUND, foreground=MUTED, font=(family, 9))
        style.configure("Section.TLabel", background=WHITE, foreground=PLUM, font=(family, 17, "bold"))
        style.configure("DialogTitle.TLabel", background=BACKGROUND, foreground=PLUM, font=(family, 17, "bold"))
        style.configure("DialogHint.TLabel", background=BACKGROUND, foreground=MUTED, font=(family, 10))
        style.configure("Error.TLabel", background=BACKGROUND, foreground=ERROR, font=(family, 10))

        field_colors = dict(fieldbackground=FIELD, foreground=INK, insertcolor=INK,
                            bordercolor=FIELD_EDGE, lightcolor=FIELD_EDGE, darkcolor=FIELD_EDGE,
                            selectbackground=LAVENDER, selectforeground=PLUM)
        style.configure("TEntry", padding=8, font=(family, 11), **field_colors)
        style.configure("TCombobox", padding=6, font=(family, 10), background=FIELD,
                        arrowcolor=PLUM, **field_colors)
        style.configure("TSpinbox", background=FIELD, arrowcolor=PLUM, **field_colors)
        focus_border = [("focus", PLUM)]
        for name in ("TEntry", "TCombobox", "TSpinbox"):
            style.map(name, bordercolor=focus_border, lightcolor=focus_border, darkcolor=focus_border,
                      fieldbackground=[("disabled", BACKGROUND), ("focus", WHITE), ("readonly", FIELD)])
        for option, color in (("background", WHITE), ("foreground", INK), ("selectBackground", LAVENDER),
                              ("selectForeground", PLUM)):
            self.option_add(f"*TCombobox*Listbox.{option}", color)

        style.configure("TButton", padding=(12, 8), font=(family, 10), background=WHITE, foreground=INK,
                        bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE, relief="flat")
        style.map("TButton", background=[("disabled", BACKGROUND), ("pressed", "#dfcce9"), ("active", LAVENDER)],
                  foreground=[("disabled", MUTED)])
        plum_states = [("disabled", "#8e6c8b"), ("pressed", "#482744"), ("active", "#754570")]
        for name in ("Primary.TButton", "AuthPrimary.TButton"):
            style.configure(name, background=PLUM, foreground=WHITE, borderwidth=0,
                            bordercolor=PLUM, lightcolor=PLUM, darkcolor=PLUM)
            style.map(name, background=plum_states, foreground=[("disabled", WHITE)],
                      bordercolor=plum_states, lightcolor=plum_states, darkcolor=plum_states)
        style.configure("Soft.TButton", background=LAVENDER, foreground=PLUM,
                        bordercolor=LAVENDER, lightcolor=LAVENDER, darkcolor=LAVENDER)
        style.map("Soft.TButton", background=[("disabled", BACKGROUND), ("active", "#dfcce9")])
        style.configure("Peach.TButton", background=PEACH_TINT, foreground=PLUM,
                        bordercolor=PEACH_TINT, lightcolor=PEACH_TINT, darkcolor=PEACH_TINT)
        style.map("Peach.TButton", background=[("disabled", BACKGROUND), ("active", PEACH)])
        style.configure("Nav.TButton", anchor="w", borderwidth=0, padding=(15, 11), background=WHITE)
        style.configure("SelectedNav.TButton", anchor="w", padding=(15, 11), background=LAVENDER, foreground=PLUM,
                        bordercolor=LAVENDER, lightcolor=LAVENDER, darkcolor=LAVENDER)

        style.configure("TScrollbar", background=LAVENDER, troughcolor=BACKGROUND, arrowcolor=PLUM,
                        bordercolor=EDGE, lightcolor=LAVENDER, darkcolor=LAVENDER)
        style.map("TScrollbar", background=[("pressed", "#c9b0d5"), ("active", "#dfcce9")])

        self.configure_auth_styles(style)
        self.configure_task_styles(style)

    def configure_task_styles(self, style: ttk.Style) -> None:
        family = self.ui_font
        self.task_icons = checklist_icons(self, PLUM, WHITE, "#a488a3", LAVENDER)
        self.hidden_icons = {name: tk.PhotoImage(master=self, width=19, height=17) for name in ("locked", "unlocked")}
        for name, icon in self.hidden_icons.items():
            draw_path(icon, PLUM, ((5, 8), (5, 4), (7, 2), (10, 2), (12, 4),
                                   (12, 8 if name == "locked" else 5)))
            icon.put(PLUM, to=(3, 8, 16, 16))
            icon.transparency_set(9, 11, True)
            icon.transparency_set(9, 12, True)
        for name, fill, color, font in (
            ("TaskKicker", WHITE, PLUM, (family, 9, "bold")),
            ("TaskDetailsTitle", WHITE, INK, (self.planner_title_font, 24, "bold")),
            ("TaskDetailsSection", WHITE, INK, (family, 11, "bold")),
            ("TaskDetailsText", WHITE, MUTED, (family, 11)),
            ("SearchHint", FIELD, MUTED, (family, 11)),
        ):
            style.configure(name + ".TLabel", background=fill, foreground=color, font=font)
        style.configure("TaskDue.TLabel", background=PEACH_TINT, foreground=PLUM, padding=(7, 3), font=(family, 9, "bold"))
        style.configure("TaskStatus.TLabel", background=LAVENDER, foreground=PLUM, padding=(7, 3), font=(family, 9, "bold"))
        style.configure("TaskFilter.TMenubutton", padding=(11, 8), background=WHITE, foreground=INK,
                        arrowcolor=PLUM, borderwidth=1, bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE,
                        font=(family, 10))
        style.map("TaskFilter.TMenubutton", background=[("active", LAVENDER), ("focus", LAVENDER)])

    def configure_auth_styles(self, style: ttk.Style) -> None:
        family = self.ui_font
        style.configure("AuthBackdrop.TFrame", background=BACKGROUND)
        style.configure("AuthCard.TFrame", background=WHITE)
        style.configure("AuthPanel.TFrame", background=WHITE, borderwidth=1, relief="solid",
                        bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE)
        for name, color, font in (
            ("Brand", PLUM, (family, 12, "bold")),
            ("Title", INK, (self.planner_title_font, 31, "bold")),
            ("Section", INK, (family, 12, "bold")),
            ("Intro", MUTED, (family, 11)),
            ("Field", INK, (family, 10, "bold")),
            ("Hint", MUTED, (family, 9)),
            ("Error", ERROR, (family, 9)),
            ("Info", PLUM, (family, 10)),
        ):
            style.configure(f"Auth{name}.TLabel", background=WHITE, foreground=color, font=font)
        style.configure("AuthBadge.TLabel", background=LAVENDER, foreground=PLUM,
                        padding=(9, 4), font=(family, 9, "bold"))
        style.configure("RecoveryQuestion.TLabel", background=LAVENDER, foreground=INK,
                        padding=(10, 5), font=(family, 10))
        style.configure("AuthFooter.TLabel", background=BACKGROUND, foreground=MUTED, font=(family, 9))

        style.configure("Auth.TEntry", padding=(10, 7), font=(family, 11), foreground=INK,
                        selectforeground=INK)
        border_states = [("invalid", ERROR), ("focus", PLUM)]
        style.map("Auth.TEntry", fieldbackground=[("focus", WHITE)], bordercolor=border_states,
                  lightcolor=border_states, darkcolor=border_states)

        style.configure("AuthPrimary.TButton", padding=(14, 10), font=(family, 11, "bold"))
        style.configure("AuthLink.TButton", padding=(6, 6), font=(family, 10), background=WHITE,
                        foreground=PLUM, borderwidth=0, relief="flat", bordercolor=WHITE,
                        lightcolor=WHITE, darkcolor=WHITE)
        style.map("AuthLink.TButton", background=[("active", LAVENDER)],
                  foreground=[("disabled", MUTED)])

    def reset_screen(self) -> None:
        self.generation += 1
        self.busy = False
        self.api.hidden_tasks_token = None
        self.view = "active"
        if self.search_timer:
            self.after_cancel(self.search_timer)
            self.search_timer = None
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.destroy()
        self.dialog = None
        if self.shell:
            self.shell.destroy()
        self.checklist = None
        self.shell = ttk.Frame(self)
        self.shell.pack(fill="both", expand=True)
        self.action_widgets = []

    def auth_panel(self, width: int, vertical_padding: int) -> tuple[ttk.Frame, ttk.Frame]:
        self.shell.configure(style="AuthBackdrop.TFrame")
        self.shell.columnconfigure(0, weight=1)
        self.shell.rowconfigure(0, weight=1)
        stage = ttk.Frame(self.shell, style="AuthBackdrop.TFrame")
        stage.grid(row=0, column=0, padx=20, pady=(18, 4))
        stage.columnconfigure(0, minsize=width)
        card = ttk.Frame(stage, style="AuthPanel.TFrame", padding=(32, vertical_padding))
        card.grid(row=0, column=0, sticky="ew")
        return stage, card

    def show_login(self, mode: str = "login", message: str = "") -> None:
        self.reset_screen()
        self.user = None
        self.api.token = None
        self.tasks_by_id = {}
        self.auth_mode = mode
        sign_in = mode == "login"
        stage, card = self.auth_panel(420, 27) if sign_in else self.auth_panel(718, 22)
        self.show_auth_brand(card)
        ttk.Label(card, text="Sign in" if sign_in else "Create account", style="AuthTitle.TLabel").pack(
            anchor="w", pady=(9, 3 if sign_in else 12))
        if sign_in:
            illustration = planner_illustration(stage, self.planner_title_font)
            illustration.grid(row=0, column=1, padx=(42, 0))
            self.shell.bind("<Configure>", lambda event: illustration.grid() if event.width >= 880
                            else illustration.grid_remove())
            hint = ("Test data clears when you close TaskBuddy." if self.admin_mode
                    else "A little space for all your plans.")
            ttk.Label(card, text=hint, style="AuthIntro.TLabel", wraplength=350).pack(anchor="w", pady=(0, 21))
            self.auth_fields = {"username": AuthField(card, "Username"),
                                "password": AuthField(card, "Password", password=True)}
            for form_field in self.auth_fields.values():
                form_field.pack(fill="x", pady=(0, 13))
        else:
            self.auth_fields = self.registration_fields(card)

        self.login_username = self.auth_fields["username"].entry
        self.login_password = self.auth_fields["password"].entry
        if sign_in and self.admin_test_account:
            self.login_username.insert(0, self.admin_test_account.username)
            self.login_password.insert(0, self.admin_test_account.password)
        self.login_error = tk.StringVar()
        self.login_feedback = ttk.Label(card, textvariable=self.login_error, wraplength=350 if sign_in else 640)
        self.auth_button = ttk.Button(card, text="Sign in" if sign_in else "Create account",
                                     style="AuthPrimary.TButton", cursor="hand2", command=self.authenticate)
        self.auth_button.pack(fill="x", pady=(8, 0))
        self.set_auth_feedback(message, info=message.startswith(("Password updated", "Your account was deleted")))
        self.action_widgets = [self.auth_button]
        links = ttk.Frame(card, style="AuthCard.TFrame")
        links.pack(fill="x", pady=(10 if sign_in else 7, 0))
        if sign_in:
            create = self.auth_link(links, "Create account", lambda: self.show_login("register"))
            create.pack(side="left")
            forgot = self.auth_link(links, "Forgot password?", self.show_password_reset)
            forgot.pack(side="right")
            if self.demo_credentials:
                quick = self.auth_link(card, "Quick sign in", self.quick_sign_in)
                quick.pack(pady=(3, 0))
                self.action_widgets.append(quick)
            self.action_widgets.extend((create, forgot))
        else:
            back = self.auth_link(links, "Back to sign in", self.show_login)
            back.pack()
            self.action_widgets.append(back)
        self.connection_var = tk.StringVar(value=self.server_description)
        ttk.Label(self.shell, textvariable=self.connection_var, style="AuthFooter.TLabel").grid(row=1, column=0, pady=(0, 16))
        self.status_var = self.connection_var
        self.bind("<Return>", self.auth_return)
        (self.auth_button if sign_in and self.admin_test_account else self.login_username).focus_set()

        def connected(result):
            self.email_reminders_enabled = result.get("email_reminders", False)
            self.server_description = "Temporary test workspace" if self.admin_mode else "Saved on this computer"
            self.connection_var.set(self.server_description)

        def unavailable(error):
            self.connection_var.set("Server unavailable - start the backend, then log in")

        self.submit(self.api.health, connected, "Checking connection...", unavailable)

    def show_auth_brand(self, card: ttk.Frame) -> None:
        brand = ttk.Frame(card, style="AuthCard.TFrame")
        brand.pack(fill="x")
        logo = tk.Canvas(brand, width=35, height=35, background=WHITE, highlightthickness=0)
        logo.pack(side="left", padx=(0, 8))
        logo.create_oval(4, 6, 34, 34, fill=PEACH, outline="")
        logo.create_polygon(3, 8, 13, 4, 24, 3, 31, 9, 30, 22, 24, 29, 11, 30, 5, 26,
                            fill=LAVENDER, outline=PLUM, smooth=True, width=1.5)
        logo.create_line(10, 16, 15, 21, 24, 11, fill=PLUM, width=2.5, capstyle="round", joinstyle="round")
        ttk.Label(brand, text="TaskBuddy", style="AuthBrand.TLabel").pack(side="left")
        if self.admin_mode:
            ttk.Label(brand, text="Admin test mode", style="AuthBadge.TLabel").pack(side="right")

    @staticmethod
    def auth_link(parent: ttk.Frame, label: str, command: Callable[[], None]) -> ttk.Button:
        return ttk.Button(parent, text=label, style="AuthLink.TButton", cursor="hand2", command=command)

    @staticmethod
    def registration_fields(card: ttk.Frame) -> dict[str, AuthField]:
        fields = {}
        for title, accent, definitions in (
            ("Your account", LAVENDER, (
                ("username", "Username", False, "3-40 letters, numbers, or any of . _ -"),
                ("email", "Email", False, "you@example.com (up to 254 characters)."),
                ("password", "Password", True, "Use 8 to 128 characters."),
                ("confirm_password", "Confirm password", True, "Enter the same password again."),
            )),
            ("Account recovery", PEACH, (
                ("security_question", "Security question", False, "Write a question in 3 to 200 characters."),
                ("security_answer", "Security answer", True, "3-200 characters, any letter case."),
            )),
        ):
            if title == "Account recovery":
                tk.Frame(card, background=EDGE, height=1).pack(fill="x", pady=(4, 10))
            heading = ttk.Frame(card, style="AuthCard.TFrame")
            heading.pack(fill="x", pady=(0, 3))
            tk.Frame(heading, background=accent, width=5, height=15).pack(side="left", padx=(0, 8))
            ttk.Label(heading, text=title, style="AuthSection.TLabel").pack(side="left")
            if title == "Account recovery":
                ttk.Label(card, text="Choose a question and answer to reset your password if you forget it.",
                          style="AuthIntro.TLabel", wraplength=650).pack(anchor="w", pady=(0, 5))
            group = ttk.Frame(card, style="AuthCard.TFrame")
            group.pack(fill="x", pady=(4, 0))
            group.columnconfigure((0, 1), weight=1, uniform="field")
            for index, (name, label, password, rule) in enumerate(definitions):
                fields[name] = AuthField(group, label, password=password, rule=rule)
                row, column = divmod(index, 2)
                fields[name].grid(row=row, column=column, sticky="new", padx=(0, 10) if column == 0 else (10, 0), pady=(0, 5))
        fields["password"].on_edit = fields["confirm_password"].clear_error
        return fields

    def set_auth_feedback(self, message: str, *, info: bool = False) -> None:
        self.login_error.set(message)
        if message:
            self.login_feedback.configure(style="AuthInfo.TLabel" if info else "AuthError.TLabel")
            self.login_feedback.pack(before=self.auth_button, anchor="w", pady=(1, 2))
        else:
            self.login_feedback.pack_forget()

    def auth_return(self, event: tk.Event) -> str | None:
        if self.user:
            return None
        if isinstance(event.widget, ttk.Button):
            if event.widget.winfo_exists():
                event.widget.invoke()
        else:
            self.authenticate()
        return "break"

    def authenticate(self) -> None:
        if self.busy:
            return
        self.set_auth_feedback("")
        username, password = self.login_username.get().strip(), self.login_password.get()
        if self.auth_mode == "register":
            for form_field in self.auth_fields.values():
                form_field.clear_error()
            confirm = self.auth_fields["confirm_password"]
            if password != confirm.entry.get():
                confirm.set_error("The passwords do not match.")
                confirm.entry.focus_set()
                return
            details = {
                "username": username, "email": self.auth_fields["email"].entry.get().strip(),
                "password": password, "security_question": self.auth_fields["security_question"].entry.get().strip(),
                "security_answer": self.auth_fields["security_answer"].entry.get().strip(),
            }
            action = lambda: self.api.register(details)
        else:
            if not username or not password:
                self.set_auth_feedback("Enter your username and password.")
                return
            action = lambda: self.api.login(username, password)
        self.submit_auth(action)

    def show_registration_errors(self, error: ApiError) -> bool:
        errors = error.field_errors
        if error.status_code == 409 and str(error) == "That username is already in use.":
            errors = {"username": str(error)}
        first = None
        for name, form_field in self.auth_fields.items():
            message = errors.get(name)
            if not message:
                continue
            if message.startswith("String should have "):
                message = "Use " + message.removeprefix("String should have ") + "."
            elif name == "username" and message.startswith("String should match pattern"):
                message = "Use letters, numbers, or any of . _ -"
            form_field.set_error(message)
            if first is None:
                first = form_field.entry
        if first is not None:
            self.connection_var.set(self.server_description)
            first.focus_set()
        return first is not None

    def quick_sign_in(self) -> None:
        if self.busy or self.user or self.auth_mode != "login" or not self.demo_credentials:
            return
        username, password = self.demo_credentials
        self.submit_auth(lambda: self.api.login(username, password), quick=True)

    def update_admin_test_credentials(self, user_id: int, username: str, password: str) -> None:
        account = self.admin_test_account
        if account and account.user_id == user_id:
            self.admin_test_account = replace(account, username=username, password=password or account.password)

    def copy_test_password(self) -> None:
        account = self.admin_test_account
        if account and self.user and self.user["user_id"] == account.user_id:
            self.clipboard_clear()
            self.clipboard_append(account.password)
            self.status_var.set("Test password copied.")

    def submit_auth(self, action: Callable[[], dict], *, quick: bool = False) -> None:
        self.set_auth_feedback("")

        def authenticated(result):
            self.login_password.delete(0, "end")
            if self.auth_mode == "register":
                self.auth_fields["confirm_password"].entry.delete(0, "end")
                self.auth_fields["security_answer"].entry.delete(0, "end")
            self.user = result["user"]
            self.show_tasks()

        def failed(error):
            if quick and isinstance(error, ApiError) and error.status_code == 401:
                self.set_auth_feedback("Quick sign in failed. Check the demo account settings or sign in manually.")
            elif self.auth_mode == "register" and isinstance(error, ApiError) and self.show_registration_errors(error):
                return
            else:
                self.set_auth_feedback(str(error))

        status = "Creating account..." if self.auth_mode == "register" else "Signing in..."
        self.submit(action, authenticated, status, failed)

    def show_tasks(self) -> None:
        self.reset_screen()
        self.tasks_by_id = {}
        self.shell.columnconfigure(1, weight=1)
        self.shell.rowconfigure(0, weight=1)

        sidebar = ttk.Frame(self.shell, style="Card.TFrame", padding=(18, 28))
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 1))
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(5, weight=1)
        ttk.Label(sidebar, text="TaskBuddy", style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 32))
        self.nav_buttons = {}
        for row, (view, title) in enumerate(VIEW_TITLES.items(), 1):
            button = ttk.Button(sidebar, text=title, style="Nav.TButton", command=lambda value=view: self.switch_view(value))
            if view == "hidden":
                button.configure(image=self.hidden_icons["locked"], compound="right")
            button.grid(row=row, column=0, sticky="ew", pady=3)
            self.nav_buttons[view] = button
        self.account_name_var = tk.StringVar(value="Signed in as\n" + self.user["username"])
        ttk.Label(sidebar, textvariable=self.account_name_var, style="Muted.TLabel", wraplength=160).grid(row=6, column=0, sticky="w", pady=(24, 14))
        self.logout_button = ttk.Button(sidebar, text="Log out", command=self.logout)
        self.account_button = ttk.Button(sidebar, text="Account settings", command=self.show_account_settings)
        self.account_button.grid(row=7, column=0, sticky="ew", pady=(0, 8))
        self.export_button = ttk.Button(sidebar, text="Export tasks to JSON", command=self.export_tasks)
        self.export_button.grid(row=8, column=0, sticky="ew", pady=(0, 8))
        copy_password = None
        if self.admin_test_account and self.user["user_id"] == self.admin_test_account.user_id:
            copy_password = ttk.Button(sidebar, text="Copy test password", command=self.copy_test_password)
            copy_password.grid(row=9, column=0, sticky="ew", pady=(0, 8))
        self.logout_button.grid(row=10 if copy_password else 9, column=0, sticky="ew")

        content = ttk.Frame(self.shell, padding=24)
        content.grid(row=0, column=1, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(2, weight=1)
        header = ttk.Frame(content)
        header.grid(row=0, column=0, sticky="ew", pady=(2, 16))
        header.columnconfigure(0, weight=1)
        self.view_title = tk.StringVar()
        ttk.Label(header, textvariable=self.view_title, foreground=INK, font=(self.planner_title_font, 28, "bold")).grid(
            row=0, column=0, sticky="w")
        self.add_button = ttk.Button(header, text="+ New task", style="Primary.TButton", command=self.add_task)
        self.add_button.grid(row=0, column=2, sticky="e")
        self.empty_button = ttk.Button(header, text="Delete all permanently", style="Peach.TButton",
                                       command=self.empty_deleted)
        self.empty_button.grid(row=0, column=1, padx=(0, 9))

        controls = ttk.Frame(content)
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        controls.columnconfigure(0, weight=1)
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(controls, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.search_hint = ttk.Label(self.search_entry, text="Search tasks", style="SearchHint.TLabel")
        self.search_hint.bind("<Button-1>", lambda event: self.search_entry.focus_set())
        self.search_entry.bind("<FocusIn>", lambda event: self.search_hint.place_forget())
        self.search_entry.bind("<FocusOut>", lambda event: self.update_search_hint())
        self.search_entry.bind("<Return>", lambda event: self.load_tasks())
        self.search_var.trace_add("write", self.queue_search)
        self.update_search_hint()

        self.status_filter = tk.StringVar(value="All statuses")
        self.sort_var = tk.StringVar(value="Newest first")
        self.filter_button = ttk.Menubutton(controls, text="Filter & sort", style="TaskFilter.TMenubutton", takefocus=True)
        self.filter_button.grid(row=0, column=1, sticky="ns")
        filters = self.planner_menu(self.filter_button)
        for heading, options, variable in (("Status", STATUS_OPTIONS, self.status_filter),
                                           ("Sort by", SORT_OPTIONS, self.sort_var)):
            if filters.index("end") is not None:
                filters.add_separator()
            filters.add_command(label=heading, state="disabled")
            for option in options:
                filters.add_radiobutton(label=option, value=option, variable=variable, command=self.load_tasks)
        filters.add_separator()
        filters.add_command(label="Refresh tasks", accelerator="F5", command=self.load_tasks)
        self.filter_button.configure(menu=filters)

        theme = ChecklistTheme(background=BACKGROUND, paper=WHITE, ink=INK, muted=MUTED, plum=PLUM,
                               border=EDGE, lavender=LAVENDER, subtasks=SUBTASK_BACKGROUND, peach=PEACH_TINT)
        self.checklist = TaskChecklist(content, self, theme)
        self.checklist.grid(row=2, column=0, sticky="nsew")
        footer = ttk.Frame(content)
        footer.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.status_var = tk.StringVar(value="Loading tasks...")
        ttk.Label(footer, textvariable=self.status_var, style="Footer.TLabel").pack(side="left")
        ttk.Label(footer, text=self.server_description, style="Footer.TLabel").pack(side="right")
        self.action_widgets = list(self.nav_buttons.values()) + [self.logout_button, self.account_button,
                              self.export_button, self.add_button, self.empty_button, self.filter_button]
        if copy_password:
            self.action_widgets.append(copy_password)
        self.bind("<Control-n>", lambda event: self.add_task())
        self.bind("<F5>", lambda event: self.load_tasks())
        self.update_view_controls()
        self.load_tasks()

    @staticmethod
    def planner_menu(parent: tk.Misc) -> tk.Menu:
        return tk.Menu(parent, tearoff=False, background=WHITE, foreground=INK, activebackground=LAVENDER,
                       activeforeground=PLUM, disabledforeground=MUTED, relief="flat", borderwidth=1)

    def update_search_hint(self) -> None:
        if not self.search_var.get() and self.focus_get() != self.search_entry:
            self.search_hint.place(x=10, rely=0.5, anchor="w")
        else:
            self.search_hint.place_forget()

    def switch_view(self, view: str) -> None:
        if self.busy or not self.user:
            return
        if view == "hidden" and not self.api.hidden_tasks_token:
            self.open_task_dialog(lambda: HiddenTasksDialog(self))
            return
        relock = self.view == "hidden" and view != "hidden"
        if relock:
            self.api.hidden_tasks_token = None
        self.show_task_view(view)
        self.load_tasks(relock=relock)

    def show_task_view(self, view: str) -> None:
        if view != self.view:
            self.tasks_by_id = {}
            self.checklist.render([], view, "Loading tasks...")
        self.view = view
        self.update_view_controls()

    def update_view_controls(self) -> None:
        self.view_title.set(VIEW_TITLES[self.view])
        for view, button in self.nav_buttons.items():
            button.configure(style="SelectedNav.TButton" if view == self.view else "Nav.TButton")
        self.nav_buttons["hidden"].configure(image=self.hidden_icons["unlocked" if self.view == "hidden" else "locked"])
        if self.view == "deleted":
            self.empty_button.grid()
        else:
            self.empty_button.grid_remove()
        self.update_buttons()

    def update_buttons(self) -> None:
        for widget in self.action_widgets:
            widget.state(["disabled"] if self.busy else ["!disabled"])
        if self.checklist is None or not self.user:
            return
        self.checklist.set_busy(self.busy)
        filtered = bool(self.search_var.get().strip() or self.status_filter.get() != "All statuses")
        if not self.busy and not self.tasks_by_id and not filtered:
            self.empty_button.state(["disabled"])
        if self.view == "deleted":
            self.add_button.state(["disabled"])

    def queue_search(self, *args: str) -> None:
        self.update_search_hint()
        if self.search_timer:
            self.after_cancel(self.search_timer)
        self.search_timer = self.after(350, self.finish_search)

    def finish_search(self) -> None:
        self.search_timer = None
        if self.busy:
            self.search_timer = self.after(150, self.finish_search)
        else:
            self.load_tasks()

    def load_tasks(self, message: str = "", *, relock: bool = False) -> None:
        if not self.user or self.busy:
            return
        params = {"view": self.view, "search": self.search_var.get(),
                  "sort": SORT_OPTIONS[self.sort_var.get()], "completion": STATUS_OPTIONS[self.status_filter.get()]}

        def loaded(tasks):
            self.tasks_by_id = {task["task_id"]: task for task in tasks}
            filtered = bool(params["search"].strip() or params["completion"] != "all")
            empty = "No matching tasks." if filtered else {
                "active": "No tasks yet.\nChoose + New task to get started.",
                "hidden": "No hidden tasks.",
                "deleted": "Recently Deleted is empty.\nDeleted tasks can be restored for seven days.",
            }[params["view"]]
            self.checklist.render(tasks, params["view"], empty)
            count = f"{len(tasks)} task{'s' if len(tasks) != 1 else ''}"
            self.status_var.set(f"{message}  {count}".strip())
            self.update_buttons()

        def fetch():
            if relock:
                self.api.lock_hidden_tasks()
            return self.api.tasks(params)

        self.submit(fetch, loaded, "Loading tasks...")

    def open_task_dialog(self, factory: Callable[[], tk.Toplevel]) -> None:
        if not self.user or self.busy:
            return
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.lift()
        else:
            self.dialog = factory()

    def show_task_details(self, item: dict, parent: dict | None = None) -> None:
        self.open_task_dialog(lambda: TaskDetailsDialog(self, item, parent))

    def add_task(self) -> None:
        if self.view != "deleted":
            self.open_task_dialog(lambda: TaskDialog(self))

    def edit_task(self, task: dict) -> None:
        if not task["is_deleted"]:
            self.open_task_dialog(lambda: TaskDialog(self, task))

    def toggle_task(self, task: dict, field: str) -> None:
        if not self.busy and not task["is_deleted"]:
            self.submit(lambda: self.api.update_task(task["task_id"], {field: not task[field]}),
                        lambda result: self.load_tasks("Task updated."), "Updating task...")

    def delete_task(self, task: dict) -> None:
        if self.busy or task["is_deleted"]:
            return
        if messagebox.askyesno("Delete task", "Move this task to Recently Deleted?\nYou can restore it for seven days.", parent=self):
            self.submit(lambda: self.api.delete_task(task["task_id"]),
                        lambda result: self.load_tasks("Task moved to Recently Deleted."), "Deleting task...")

    def restore_task(self, task: dict) -> None:
        if not self.busy and task["is_deleted"]:
            self.submit(lambda: self.api.restore_task(task["task_id"]),
                        lambda result: self.load_tasks("Task restored to My tasks."), "Restoring task...")

    def empty_deleted(self) -> None:
        if self.busy:
            return
        if messagebox.askyesno("Permanently delete tasks", "Permanently delete ALL tasks in Recently Deleted, including any hidden by your search or filter?\nThis cannot be undone.", parent=self):
            self.submit(self.api.empty_deleted, lambda result: self.load_tasks(f"Permanently deleted {result['deleted_count']} tasks."), "Deleting tasks...")

    def logout(self) -> None:
        if not self.busy:
            if self.view == "hidden":
                self.api.hidden_tasks_token = None
                self.show_task_view("active")
            self.submit(
                self.api.logout, lambda result: self.show_login(), "Logging out...",
                lambda error: self.show_login(message="Signed out on this computer. The server could not be reached."),
            )

    def submit(self, action: Callable[[], object], on_success: Callable, message: str,
               on_error: Callable[[Exception], None] | None = None) -> bool:
        if self.busy or self.closing:
            return False
        generation = self.generation
        self.busy = True
        self.status_var.set(message)
        self.update_buttons()

        def worker():
            try:
                result = action()
                self.results.put((generation, on_success, on_error, result, None))
            except Exception as error:
                self.results.put((generation, on_success, on_error, None, error))

        threading.Thread(target=worker, daemon=True).start()
        return True

    def drain_results(self) -> None:
        while True:
            try:
                generation, on_success, on_error, result, error = self.results.get_nowait()
            except queue.Empty:
                break
            if generation != self.generation or self.closing:
                continue
            self.busy = False
            self.update_buttons()
            if error:
                self.status_var.set("The request could not finish.")
                if isinstance(error, ApiError) and error.status_code == 401 and self.user:
                    self.show_login(message="Your session has ended. Please log in again.")
                elif isinstance(error, ApiError) and error.status_code == 403 and self.view == "hidden":
                    if self.dialog and self.dialog.winfo_exists():
                        self.dialog.destroy()
                        self.dialog = None
                    self.switch_view("active")
                elif on_error:
                    on_error(error)
                elif not self.user:
                    self.login_error.set(str(error))
                else:
                    messagebox.showerror("TaskBuddy", str(error), parent=self)
            else:
                on_success(result)
        if not self.closing:
            self.poll_timer = self.after(70, self.drain_results)

    def close(self) -> None:
        self.closing = True
        self.api.token = None
        self.api.hidden_tasks_token = None
        self.after_cancel(self.poll_timer)
        if self.search_timer:
            self.after_cancel(self.search_timer)
        self.destroy()

    def add_subtask(self, task: dict) -> None:
        if not task["is_deleted"]:
            self.open_task_dialog(lambda: TaskDialog(self, parent_task=task))

    def edit_subtask(self, child: dict, task: dict) -> None:
        if not task["is_deleted"]:
            self.open_task_dialog(lambda: TaskDialog(self, child, parent_task=task))

    def toggle_subtask(self, child: dict) -> None:
        if not self.busy and self.view != "deleted":
            self.submit(lambda: self.api.update_subtask(child["subtask_id"], {"is_completed": not child["is_completed"]}),
                        lambda result: self.load_tasks("Subtask updated."), "Updating subtask...")

    def delete_subtask(self, child: dict) -> None:
        if self.busy or self.view == "deleted":
            return
        if messagebox.askyesno("Delete subtask", "Permanently delete this subtask and its reminder?", parent=self):
            self.submit(lambda: self.api.delete_subtask(child["subtask_id"]),
                        lambda result: self.load_tasks("Subtask deleted."), "Deleting subtask...")

    def manage_reminder(self, item: dict, target_type: str = "task") -> None:
        if self.view != "deleted" and not item.get("is_deleted"):
            self.open_task_dialog(lambda: ReminderDialog(self, item, target_type))

    def show_account_settings(self) -> None:
        if not self.user or self.busy:
            return
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        self.dialog=AccountDialog(self)

    def export_tasks(self) -> None:
        if not self.user or self.busy:
            return
        path=filedialog.asksaveasfilename(parent=self,title="Export tasks",defaultextension=".json",
                                        initialfile="taskbuddy-tasks.json",filetypes=[("JSON files","*.json")])
        if not path:
            return

        includes_hidden = bool(self.api.hidden_tasks_token)

        def saved(data):
            for task in data["tasks"]:
                if due := self.task_dates.get(task):
                    task["due_date"] = due
            try:
                with open(path,"w",encoding="utf-8") as file:
                    json.dump(data,file,ensure_ascii=False,indent=2)
            except OSError as error:
                messagebox.showerror("Export tasks",f"The file could not be saved: {error}",parent=self)
                return
            self.status_var.set(("Tasks exported to " if includes_hidden else "Visible tasks exported to ") + path)

        self.submit(self.api.export_tasks,saved,"Exporting tasks...")

    def show_password_reset(self) -> None:
        self.reset_screen()
        self.user = None
        self.api.token = None
        self.auth_mode = "recovery"
        self.recovery_for = None
        _, card = self.auth_panel(656, 18)
        self.show_auth_brand(card)
        ttk.Label(card, text="Reset your password", style="AuthTitle.TLabel").pack(anchor="w", pady=(8, 10))

        ttk.Label(card, text="1. Find your account", style="AuthSection.TLabel").pack(anchor="w", pady=(0, 4))
        lookup = ttk.Frame(card, style="AuthCard.TFrame")
        lookup.pack(fill="x")
        lookup.columnconfigure(0, weight=1)
        username = AuthField(lookup, "Username")
        username.grid(row=0, column=0, sticky="ew")
        self.recovery_username = username.entry
        load = ttk.Button(lookup, text="Load recovery question", style="Soft.TButton", cursor="hand2",
                          command=self.load_recovery_question)
        load.grid(row=0, column=1, sticky="se", padx=(10, 0))

        ttk.Label(card, text="2. Answer and choose a new password", style="AuthSection.TLabel").pack(
            anchor="w", pady=(12, 4))
        self.recovery_question_var = tk.StringVar(value="Your security question will appear here.")
        ttk.Label(card, textvariable=self.recovery_question_var, style="RecoveryQuestion.TLabel", wraplength=565).pack(
            fill="x", pady=(0, 9))
        answer = AuthField(card, "Recovery answer", password=True)
        answer.pack(fill="x", pady=(0, 8))
        self.recovery_answer = answer.entry
        passwords = ttk.Frame(card, style="AuthCard.TFrame")
        passwords.pack(fill="x")
        passwords.columnconfigure((0, 1), weight=1, uniform="password")
        password = AuthField(passwords, "New password", password=True, rule="Use 8 to 128 characters.")
        confirm = AuthField(passwords, "Confirm new password", password=True)
        password.grid(row=0, column=0, sticky="new", padx=(0, 7))
        confirm.grid(row=0, column=1, sticky="new", padx=(7, 0))
        self.recovery_password, self.recovery_confirm = password.entry, confirm.entry

        self.login_error = tk.StringVar()
        ttk.Label(card, textvariable=self.login_error, style="AuthError.TLabel", wraplength=585).pack(
            anchor="w", pady=(2, 5))
        save = ttk.Button(card, text="Reset password", style="AuthPrimary.TButton", cursor="hand2",
                          command=self.finish_password_reset)
        save.pack(fill="x")
        back = self.auth_link(card, "Back to sign in", self.show_login)
        back.pack(pady=(5, 0))
        self.status_var = tk.StringVar()
        ttk.Label(self.shell, textvariable=self.status_var, style="AuthFooter.TLabel").grid(row=1, column=0, pady=(0, 16))
        self.action_widgets = [load, save, back]
        self.bind("<Return>", lambda event: self.finish_password_reset())
        self.recovery_username.focus_set()

    def load_recovery_question(self) -> None:
        if self.busy:
            return
        username=self.recovery_username.get().strip()
        if not username:
            self.login_error.set("Enter your username.")
            return
        self.login_error.set("")

        def loaded(result):
            self.recovery_for=username
            self.recovery_question_var.set(result["security_question"])
            self.status_var.set("Answer your question, then choose a new password.")
            self.recovery_answer.focus_set()

        self.submit(lambda:self.api.recovery_question(username),loaded,"Loading question...",
                    lambda error:self.login_error.set(str(error)))

    def finish_password_reset(self) -> None:
        if self.busy:
            return
        username=self.recovery_username.get().strip()
        if username!=self.recovery_for:
            self.login_error.set("Load the recovery question for this username first.")
            return
        password=self.recovery_password.get()
        answer=self.recovery_answer.get()
        if password!=self.recovery_confirm.get():
            self.login_error.set("The new passwords do not match.")
            return
        if not 8 <= len(password) <= 128 or not answer.strip():
            self.login_error.set("Enter your answer and a new password of 8-128 characters.")
            return
        self.login_error.set("")
        details = {"username": username, "security_answer": answer, "new_password": password}

        def updated(result):
            account = self.admin_test_account
            if account and username.casefold() == account.username.casefold():
                self.update_admin_test_credentials(account.user_id, account.username, password)
            self.show_login(message="Password updated. Sign in with your new password.")

        self.submit(lambda: self.api.reset_password(details),
                    updated,
                    "Updating password...",lambda error:self.login_error.set(str(error)))
