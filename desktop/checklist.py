from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from desktop.app import TaskBuddyApp


TASK_INSET = 13
TASK_CHECK_GAP = 11
MENU_GAP = 7
PROGRESS_GAP = 9
SUBTASK_INDENT = 21
SUBTASK_INSET = 12
SUBTASK_CHECK_GAP = 9


def rounded_image(root: tk.Misc, size: int, radius: int, fill: str, outline: str) -> tk.PhotoImage:
    sprite = tk.PhotoImage(master=root, width=size, height=size)
    for y in range(size):
        for x in range(size):
            dx = max(radius - x, x - (size - radius - 1), 0)
            dy = max(radius - y, y - (size - radius - 1), 0)
            distance = dx * dx + dy * dy
            if distance <= radius * radius:
                color = outline if (distance > (radius - 1) ** 2 or x in (0, size - 1)
                                    or y in (0, size - 1)) else fill
                sprite.put(color, (x, y))
    return sprite


def rounded_frame(style: ttk.Style, root: tk.Misc, name: str, fill: str,
                  outline: str, radius: int = 9) -> tk.PhotoImage:
    sprite = rounded_image(root, 2 * radius + 3, radius, fill, outline)
    element = name + ".border"
    style.element_create(element, "image", sprite, border=radius + 1, sticky="nsew")
    style.layout(name + ".TFrame", [(element, {"sticky": "nsew"})])
    return sprite


def draw_path(sprite: tk.PhotoImage, color: str, points: tuple[tuple[int, int], ...]) -> None:
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        steps = max(abs(x1 - x0), abs(y1 - y0))
        for i in range(steps + 1):
            x = round(x0 + (x1 - x0) * i / steps)
            y = round(y0 + (y1 - y0) * i / steps)
            sprite.put(color, to=(x, y, x + 2, y + 2))


def checklist_icons(root: tk.Misc, ink: str, paper: str, border: str, tint: str) -> dict[str, tk.PhotoImage]:
    icons = {name: tk.PhotoImage(master=root, width=19, height=16) for name in ("more", "expand", "collapse")}
    for x in (2, 8, 14):
        icons["more"].put(ink, to=(x, 7, x + 3, 10))
    draw_path(icons["expand"], ink, ((5, 4), (9, 7), (5, 10)))
    draw_path(icons["collapse"], ink, ((3, 6), (7, 10), (11, 6)))
    icons["check"] = rounded_image(root, 20, 4, paper, border)
    icons["hover_check"] = rounded_image(root, 20, 4, tint, ink)
    icons["done"] = rounded_image(root, 20, 4, ink, ink)
    icons["locked_check"] = rounded_image(root, 20, 4, tint, border)
    icons["locked_done"] = rounded_image(root, 20, 4, border, border)
    for name in ("done", "locked_done"):
        draw_path(icons[name], paper, ((4, 9), (8, 13), (14, 6)))
    return icons


class ScrollPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc, *, background: str, body_style: str = "TFrame") -> None:
        super().__init__(parent, style=body_style)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, background=background, highlightthickness=0, yscrollincrement=24,
                                takefocus=False, width=1, height=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(5, 0))
        self.columnconfigure(1, minsize=self.scrollbar.winfo_reqwidth() + 5)
        self.scrollbar_visible = True
        self.canvas.configure(yscrollcommand=self.scroll_changed)
        self.body = ttk.Frame(self.canvas, style=body_style)
        self.body_window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.viewport_width = 0
        self.body_size = (0, 0)
        self.pending_wraps: dict[ttk.Label, int] = {}
        self.wrap_widths: dict[ttk.Label, int] = {}
        self.wrap_job: str | None = None
        self.body.bind("<Configure>", self.update_extent)
        self.canvas.bind("<Configure>", self.fit_width)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(sequence, self.scroll_wheel)
        self.bind("<Prior>", lambda event: self.page(-1))
        self.bind("<Next>", lambda event: self.page(1))
        self.bind("<FocusIn>", self.reveal_focused)
        self.track_children(self.canvas)

    def fit_width(self, event: tk.Event) -> None:
        if event.width != self.viewport_width:
            self.viewport_width = event.width
            self.canvas.itemconfigure(self.body_window, width=event.width)

    def update_extent(self, event: tk.Event) -> None:
        size = (event.width, event.height)
        if size != self.body_size:
            self.body_size = size
            self.canvas.configure(scrollregion=(0, 0, *size))

    def wrap_label(self, label: ttk.Label) -> None:
        measured = 0

        def resized(event: tk.Event) -> None:
            nonlocal measured
            if event.width <= 2 or event.width == measured:
                return
            measured = event.width
            self.pending_wraps[label] = measured
            if self.wrap_job is None:
                self.wrap_job = self.after_idle(self.apply_wraps)

        def removed(event: tk.Event) -> None:
            self.pending_wraps.pop(label, None)
            self.wrap_widths.pop(label, None)

        label.bind("<Configure>", resized)
        label.bind("<Destroy>", removed)

    def apply_wraps(self) -> None:
        self.wrap_job = None
        pending, self.pending_wraps = self.pending_wraps, {}
        for label, width in pending.items():
            self.set_wrap_width(label, width)

    def set_wrap_width(self, label: ttk.Label, width: int) -> None:
        length = width - 2
        if length > 0 and self.wrap_widths.get(label) != length:
            self.wrap_widths[label] = length
            label.configure(wraplength=length)

    def destroy(self) -> None:
        if self.wrap_job is not None:
            self.after_cancel(self.wrap_job)
            self.wrap_job = None
        super().destroy()

    def scroll_changed(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        visible = float(first) > 0 or float(last) < 1
        if visible != self.scrollbar_visible:
            self.scrollbar_visible = visible
            if visible:
                self.scrollbar.grid()
            else:
                self.scrollbar.grid_remove()

    def track_children(self, widget: tk.Misc) -> None:
        if isinstance(widget, tk.Menu):
            return
        tags = widget.bindtags()
        if str(self) not in tags:
            widget.bindtags((tags[0], str(self), *tags[1:]))
        for child in widget.winfo_children():
            self.track_children(child)

    def scroll_wheel(self, event: tk.Event) -> str:
        if event.num in (4, 5):
            amount = -2 if event.num == 4 else 2
        else:
            steps = max(1, abs(event.delta) // 120)
            amount = -steps if event.delta > 0 else steps
        self.canvas.yview_scroll(amount, "units")
        return "break"

    def page(self, amount: int) -> str:
        self.canvas.yview_scroll(amount, "pages")
        return "break"

    def reveal_focused(self, event: tk.Event) -> None:
        widget = event.widget
        if widget == self.canvas or not widget.winfo_viewable():
            return
        top = widget.winfo_rooty() - self.canvas.winfo_rooty()
        bottom = top + widget.winfo_height()
        height = self.canvas.winfo_height()
        if top < 0 or bottom > height:
            offset = self.canvas.canvasy(0) + (top - 12 if top < 0 else bottom - height + 12)
            self.canvas.yview_moveto(max(0, offset) / max(1, self.body.winfo_height()))


class ChecklistCheck(ttk.Checkbutton):
    def __init__(self, parent: ttk.Frame, completed: bool, action: Callable[[], None], style: str) -> None:
        super().__init__(parent, cursor="hand2", style=style)
        self.variable = str(self) + ".checked"
        self.set_completed(completed)

        def toggle() -> None:
            self.tk.globalsetvar(self.variable, int(self.completed))
            action()

        self.configure(variable=self.variable, command=toggle)

    def set_completed(self, completed: bool) -> None:
        self.completed = completed
        self.tk.globalsetvar(self.variable, int(completed))

    def destroy(self) -> None:
        super().destroy()
        self.tk.globalunsetvar(self.variable)


class TaskChecklist(ScrollPanel):
    def __init__(self, parent: ttk.Frame, app: "TaskBuddyApp") -> None:
        super().__init__(parent, background=ttk.Style(app).lookup("TFrame", "background"))
        self.app = app
        self.view = ""
        self.expanded: set[int] = set()
        self.rows: dict[int, TaskRow] = {}
        self.controls: set[ttk.Widget] = set()
        self.focus_targets: dict[tuple, tk.Misc] = {}
        self.empty_label: ttk.Label | None = None
        self.busy = False
        self.divider_color = ttk.Style(self).lookup("Subtask.TSeparator", "background")
        self.body.columnconfigure(0, weight=1)

    def set_busy(self, busy: bool) -> None:
        if busy == self.busy:
            return
        self.busy = busy
        state = ["disabled" if busy else "!disabled"]
        for widget in self.controls:
            widget.state(state)

    def render(self, tasks: list[dict], view: str, empty: str) -> None:
        if view != self.view:
            self.canvas.yview_moveto(0)
        self.view = view
        focused = self.focus_get()
        focus_key = getattr(focused, "checklist_key", None)
        visible = {task["task_id"] for task in tasks}
        for task_id in self.rows.keys() - visible:
            self.rows.pop(task_id).group.destroy()

        if tasks and self.empty_label is not None:
            self.empty_label.destroy()
            self.empty_label = None
        elif not tasks:
            if self.empty_label is None:
                self.empty_label = ttk.Label(self.body, text=empty, style="Footer.TLabel", justify="center")
                self.empty_label.grid(row=0, column=0, pady=46)
                self.track_children(self.empty_label)
            else:
                self.empty_label.configure(text=empty)

        for position, task in enumerate(tasks):
            task_id = task["task_id"]
            row = self.rows.get(task_id)
            if row and row.item["is_deleted"] != task["is_deleted"]:
                row.group.destroy()
                row = None
            if row is None:
                row = self.rows[task_id] = TaskRow(self, task)
            else:
                row.update(task)
            row.place(position)
        replacement = self.focus_targets.get(focus_key)
        if replacement is not None and replacement is not focused:
            replacement.focus_set()

    def register_widget(self, widget: tk.Misc, key: tuple, *,
                        control: bool = False, locked: bool = False) -> None:
        widget.checklist_key = key
        self.focus_targets[key] = widget
        if control and not locked:
            self.controls.add(widget)
        if locked or (control and self.busy):
            widget.state(["disabled"])

        def removed(event: tk.Event) -> None:
            self.controls.discard(widget)
            if self.focus_targets.get(key) is widget:
                self.focus_targets.pop(key)

        widget.bind("<Destroy>", removed, add="+")

    def checkbox(self, parent: ttk.Frame, item: dict, command: Callable[[], None],
                 key: tuple, *, child: bool = False, deleted: bool = False) -> ChecklistCheck:
        check = ChecklistCheck(parent, item["is_completed"], command,
                               "Subtask.TCheckbutton" if child else "Task.TCheckbutton")
        self.register_widget(check, (*key, "check"), control=True, locked=deleted)
        return check

    def menu_button(self, parent: ttk.Frame, commands: list[tuple[str, Callable[[], None]]],
                    key: tuple, *, child: bool = False) -> tuple[ttk.Menubutton, tk.Menu]:
        button = ttk.Menubutton(parent, text="⋯", image=self.app.task_icons["more"], compound="image",
                                width=3, takefocus=True, cursor="hand2",
                                style="SubtaskMenu.TMenubutton" if child else "TaskMenu.TMenubutton")
        menu = self.app.planner_menu(button)
        for label, command in commands:
            menu.add_command(label=label, command=command)
        button.configure(menu=menu)
        self.register_widget(button, (*key, "menu"), control=True)
        return button, menu

    def bind_details(self, row: ttk.Frame, widgets: tuple[tk.Misc, ...], command: Callable[[], None],
                     key: tuple, *, card: bool = False) -> None:
        def open_details(event: tk.Event) -> str:
            command()
            return "break"

        for widget in (row, *widgets):
            widget.bind("<Button-1>", lambda event: row.focus_set())
            widget.bind("<Double-Button-1>", open_details)
        row.bind("<Return>", open_details)
        row.bind("<space>", open_details)
        if card:
            row.bind("<FocusIn>", lambda event: row.configure(style="FocusedTaskCard.TFrame"))
            row.bind("<FocusOut>", lambda event: row.configure(style="TaskCard.TFrame"))
        self.register_widget(row, (*key, "details"))


class TaskRow:
    def __init__(self, checklist: TaskChecklist, task: dict) -> None:
        self.checklist = checklist
        self.app = checklist.app
        self.item = task
        self.key = ("task", task["task_id"])
        self.position = -1
        self.group = ttk.Frame(checklist.body)
        self.row = ttk.Frame(self.group, style="TaskCard.TFrame", padding=(TASK_INSET, 10), takefocus=True)
        self.row.pack(fill="x")
        self.row.columnconfigure(1, weight=1)
        self.check = checklist.checkbox(self.row, task, lambda: self.app.toggle_task(self.item, "is_completed"),
                                        self.key, deleted=task["is_deleted"])
        self.check.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, TASK_CHECK_GAP))
        self.title = ttk.Label(self.row, text=task["title"], cursor="hand2", width=1, style=self.title_style())
        checklist.wrap_label(self.title)
        self.title.grid(row=0, column=1, sticky="ew")
        meta = ttk.Frame(self.row, style="Card.TFrame")
        meta.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        self.due_text = self.app.task_dates.label(task)
        self.due = ttk.Label(meta, text=self.due_text, style="Muted.TLabel")
        self.due.pack(side="left")
        self.pinned = ttk.Label(meta, text="Pinned", style="TaskDue.TLabel")
        self.show_pin(task["is_pinned"])

        def details() -> None:
            self.app.show_task_details(self.item)

        checklist.bind_details(self.row, (self.title, meta, self.due, self.pinned), details, self.key, card=True)
        commands = [("View details", details)]
        if task["is_deleted"]:
            commands.append(("Restore", lambda: self.app.restore_task(self.item)))
        else:
            commands.extend([
                (self.pin_action(), lambda: self.app.toggle_task(self.item, "is_pinned")),
                (self.hide_action(), lambda: self.app.toggle_task(self.item, "is_hidden")),
                ("Delete", lambda: self.app.delete_task(self.item)),
            ])
        more, self.menu = checklist.menu_button(self.row, commands, self.key)
        more.grid(row=0, column=3, rowspan=2, padx=(MENU_GAP, 0), sticky="e")
        self.progress: ttk.Button | None = None
        self.progress_text = ""
        self.panel: ttk.Frame | None = None
        self.panel_visible = False
        self.subtasks: dict[int, SubtaskRow] = {}
        checklist.track_children(self.group)
        self.update_progress()
        occupied = 2 * TASK_INSET + self.check.winfo_reqwidth() + TASK_CHECK_GAP + more.winfo_reqwidth() + MENU_GAP
        if self.progress is not None:
            occupied += self.progress.winfo_reqwidth() + PROGRESS_GAP
        checklist.set_wrap_width(self.title, checklist.viewport_width - occupied)
        self.sync_expansion()

    def place(self, position: int) -> None:
        if position != self.position:
            self.position = position
            self.group.grid(row=position, column=0, sticky="ew", pady=(0, 10))

    def title_style(self) -> str:
        return "TaskDoneTitle.TLabel" if self.item["is_completed"] else "TaskTitle.TLabel"

    def show_pin(self, pinned: bool) -> None:
        if pinned:
            self.pinned.pack(side="left", padx=(7, 0))
        else:
            self.pinned.pack_forget()

    def pin_action(self) -> str:
        return "Unpin" if self.item["is_pinned"] else "Pin"

    def hide_action(self) -> str:
        return "Unhide" if self.item["is_hidden"] else "Hide"

    def update(self, task: dict) -> None:
        previous = self.item
        self.item = task
        if previous["is_completed"] != task["is_completed"]:
            self.check.set_completed(task["is_completed"])
            self.title.configure(style=self.title_style())
        if previous["title"] != task["title"]:
            self.title.configure(text=task["title"])
        due = self.app.task_dates.label(task)
        if due != self.due_text:
            self.due_text = due
            self.due.configure(text=due)
        if previous["is_pinned"] != task["is_pinned"]:
            self.show_pin(task["is_pinned"])
            if not task["is_deleted"]:
                self.menu.entryconfigure(1, label=self.pin_action())
        if previous["is_hidden"] != task["is_hidden"] and not task["is_deleted"]:
            self.menu.entryconfigure(2, label=self.hide_action())
        if previous["subtasks"] != task["subtasks"]:
            self.update_progress()
            if self.panel is not None:
                self.update_subtasks()
        self.sync_expansion()

    def progress_icon(self) -> tk.PhotoImage:
        return self.app.task_icons["collapse" if self.item["task_id"] in self.checklist.expanded else "expand"]

    def update_progress(self) -> None:
        children = self.item["subtasks"]
        text = f'{sum(child["is_completed"] for child in children)} of {len(children)} done' if children else ""
        if text == self.progress_text:
            return
        if not text:
            self.progress.grid_remove()
        else:
            if self.progress is None:
                self.progress = ttk.Button(self.row, image=self.progress_icon(), compound="left",
                                           style="ChecklistProgress.TButton", cursor="hand2",
                                           command=self.toggle_expansion)
                self.checklist.register_widget(self.progress, (*self.key, "expand"), control=True)
                self.checklist.track_children(self.progress)
            self.progress.configure(text=text)
            if not self.progress_text:
                self.progress.grid(row=0, column=2, rowspan=2, padx=(PROGRESS_GAP, 0), sticky="e")
        self.progress_text = text

    def toggle_expansion(self) -> None:
        task_id = self.item["task_id"]
        if task_id in self.checklist.expanded:
            self.checklist.expanded.discard(task_id)
        else:
            self.checklist.expanded.add(task_id)
        self.sync_expansion()

    def sync_expansion(self) -> None:
        show = bool(self.item["subtasks"]) and self.item["task_id"] in self.checklist.expanded
        if show == self.panel_visible:
            return
        self.panel_visible = show
        if show:
            if self.panel is None:
                self.panel = ttk.Frame(self.group, style="SubtaskPanel.TFrame", padding=(SUBTASK_INSET, 4))
                self.panel.columnconfigure(0, weight=1)
                self.checklist.track_children(self.panel)
                self.update_subtasks()
            self.panel.pack(fill="x", padx=(SUBTASK_INDENT, 0), pady=(6, 0))
        else:
            self.panel.pack_forget()
        self.progress.configure(image=self.progress_icon())

    def update_subtasks(self) -> None:
        children = self.item["subtasks"]
        visible = {child["subtask_id"] for child in children}
        for child_id in self.subtasks.keys() - visible:
            self.subtasks.pop(child_id).destroy()
        for position, child in enumerate(children):
            child_id = child["subtask_id"]
            row = self.subtasks.get(child_id)
            if row is None:
                row = self.subtasks[child_id] = SubtaskRow(self, child)
            else:
                row.update(child)
            row.place(position)


class SubtaskRow:
    def __init__(self, task: TaskRow, child: dict) -> None:
        self.task = task
        self.checklist = task.checklist
        self.app = task.app
        self.item = child
        self.position = -1
        self.divider: tk.Frame | None = None
        key = ("subtask", child["subtask_id"])
        self.row = ttk.Frame(task.panel, style="SubtaskRow.TFrame", padding=(0, 6), takefocus=True)
        self.row.columnconfigure(1, weight=1)
        deleted = task.item["is_deleted"]
        self.check = self.checklist.checkbox(self.row, child, lambda: self.app.toggle_subtask(self.item),
                                             key, child=True, deleted=deleted)
        self.check.grid(row=0, column=0, sticky="nw", padx=(0, SUBTASK_CHECK_GAP))
        self.title = ttk.Label(self.row, text=child["title"], style="SubtaskTitle.TLabel", width=1, cursor="hand2")
        self.checklist.wrap_label(self.title)
        self.title.grid(row=0, column=1, sticky="ew")
        self.note = ttk.Label(self.row, style="SubtaskHint.TLabel", width=1)
        self.checklist.wrap_label(self.note)
        self.preview = ""
        self.update_note(child["description"])

        def details() -> None:
            self.app.show_task_details(self.item, self.task.item)

        self.checklist.bind_details(self.row, (self.title, self.note), details, key)
        commands = [("View details", details)]
        if not deleted:
            commands.extend([
                ("Edit subtask", lambda: self.app.edit_subtask(self.item, self.task.item)),
                (self.reminder_action(), lambda: self.app.manage_reminder(self.item, "subtask")),
                ("Delete subtask", lambda: self.app.delete_subtask(self.item)),
            ])
        more, self.menu = self.checklist.menu_button(self.row, commands, key, child=True)
        more.grid(row=0, column=2, rowspan=2, padx=(MENU_GAP, 0), sticky="e")
        occupied = (SUBTASK_INDENT + 2 * SUBTASK_INSET + self.check.winfo_reqwidth() + SUBTASK_CHECK_GAP
                    + more.winfo_reqwidth() + MENU_GAP)
        width = self.checklist.viewport_width - occupied
        self.checklist.set_wrap_width(self.title, width)
        self.checklist.set_wrap_width(self.note, width)
        self.checklist.track_children(self.row)

    def place(self, position: int) -> None:
        if self.position == position:
            return
        self.position = position
        self.row.grid(row=2 * position + 1, column=0, sticky="ew")
        if position:
            if self.divider is None:
                self.divider = tk.Frame(self.task.panel, height=1, background=self.checklist.divider_color)
                self.checklist.track_children(self.divider)
            self.divider.grid(row=2 * position, column=0, sticky="ew", padx=(29, 31))
        elif self.divider is not None:
            self.divider.grid_remove()

    def update_note(self, description: str) -> None:
        description = " ".join(description.split())
        preview = description if len(description) <= 220 else description[:217].rstrip() + "..."
        if preview == self.preview:
            return
        if preview:
            self.note.configure(text=preview)
            if not self.preview:
                self.note.grid(row=1, column=1, sticky="ew", pady=(2, 0))
        else:
            self.note.grid_remove()
        self.preview = preview

    def reminder_action(self) -> str:
        return "Edit reminder" if self.item.get("reminder") else "Set reminder"

    def update(self, child: dict) -> None:
        previous = self.item
        self.item = child
        if previous["is_completed"] != child["is_completed"]:
            self.check.set_completed(child["is_completed"])
        if previous["title"] != child["title"]:
            self.title.configure(text=child["title"])
        if previous["description"] != child["description"]:
            self.update_note(child["description"])
        if not self.task.item["is_deleted"] and bool(previous.get("reminder")) != bool(child.get("reminder")):
            self.menu.entryconfigure(2, label=self.reminder_action())

    def destroy(self) -> None:
        self.row.destroy()
        if self.divider is not None:
            self.divider.destroy()
