from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from desktop.app import TaskBuddyApp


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


def wrap_label(label: ttk.Label, padding: int = 2) -> None:
    def resized(event):
        width = max(1, event.width - padding)
        if str(label.cget("wraplength")) != str(width):
            label.configure(wraplength=width)

    label.bind("<Configure>", resized)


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
        self.canvas.configure(yscrollcommand=self.scroll_changed)
        self.body = ttk.Frame(self.canvas, style=body_style)
        self.body_window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", self.update_extent)
        self.canvas.bind("<Configure>", self.fit_width)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self.scroll_wheel)
        self.canvas.bind("<Prior>", lambda event: self.page(-1))
        self.canvas.bind("<Next>", lambda event: self.page(1))
        self.canvas.bind("<FocusIn>", self.reveal_focused)

    def fit_width(self, event: tk.Event) -> None:
        if event.widget == self.canvas:
            self.canvas.itemconfigure(self.body_window, width=event.width)

    def update_extent(self, event: tk.Event | None = None) -> None:
        self.canvas.configure(scrollregion=(0, 0, self.body.winfo_width(), self.body.winfo_height()))

    def scroll_changed(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        visible = float(first) > 0 or float(last) < 1
        if visible != bool(self.scrollbar.winfo_manager()):
            if visible:
                self.scrollbar.grid()
            else:
                self.scrollbar.grid_remove()

    def track_children(self, widget: tk.Misc) -> None:
        if isinstance(widget, tk.Menu):
            return
        tags = widget.bindtags()
        if str(self.canvas) not in tags:
            widget.bindtags((tags[0], str(self.canvas), *tags[1:]))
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
        self.tk.globalsetvar(self.variable, int(completed))

        def toggle() -> None:
            self.tk.globalsetvar(self.variable, int(completed))
            action()

        self.configure(variable=self.variable, command=toggle)

    def destroy(self) -> None:
        super().destroy()
        self.tk.globalunsetvar(self.variable)


class TaskChecklist(ScrollPanel):
    def __init__(self, parent: ttk.Frame, app: "TaskBuddyApp") -> None:
        super().__init__(parent, background=ttk.Style(app).lookup("TFrame", "background"))
        self.app = app
        self.view = ""
        self.expanded: set[int] = set()
        self.controls: list[ttk.Widget] = []
        self.focus_targets: dict[tuple, tk.Misc] = {}

    def set_busy(self, busy: bool) -> None:
        for widget in self.controls:
            widget.state(["disabled"] if busy else ["!disabled"])

    def render(self, tasks: list[dict], view: str, empty: str) -> None:
        if view != self.view:
            self.canvas.yview_moveto(0)
        focus = getattr(self.focus_get(), "checklist_key", None)
        self.view = view
        self.controls.clear()
        self.focus_targets.clear()
        for child in self.body.winfo_children():
            child.destroy()
        if tasks:
            for task in tasks:
                self.task_row(task)
        else:
            ttk.Label(self.body, text=empty, style="Footer.TLabel", justify="center").pack(pady=46)
        self.track_children(self.body)
        if focus in self.focus_targets:
            self.focus_targets[focus].focus_set()

    def remember_focus(self, widget: tk.Misc, key: tuple) -> None:
        widget.checklist_key = key
        self.focus_targets[key] = widget

    def checkbox(self, parent: ttk.Frame, item: dict, command: Callable[[], None], *,
                 child: bool = False, deleted: bool = False) -> ttk.Checkbutton:
        check = ChecklistCheck(parent, item["is_completed"], command,
                               "Subtask.TCheckbutton" if child else "Task.TCheckbutton")
        if deleted:
            check.state(["disabled"])
        else:
            self.controls.append(check)
        key = ("subtask", item["subtask_id"]) if child else ("task", item["task_id"])
        self.remember_focus(check, (*key, "check"))
        return check

    def menu_button(self, parent: ttk.Frame, commands: list[tuple[str, Callable[[], None]]], *,
                    child: bool = False) -> ttk.Menubutton:
        button = ttk.Menubutton(parent, text="⋯", image=self.app.task_icons["more"], compound="image",
                                width=3, takefocus=True, cursor="hand2",
                                style="SubtaskMenu.TMenubutton" if child else "TaskMenu.TMenubutton")
        menu = self.app.planner_menu(button)
        for label, command in commands:
            menu.add_command(label=label, command=command)
        button.configure(menu=menu)
        self.controls.append(button)
        return button

    def bind_details(self, row: ttk.Frame, widgets: tuple[tk.Misc, ...], command: Callable[[], None],
                     *, key: tuple, card: bool = False) -> None:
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
        self.remember_focus(row, key)

    def task_row(self, task: dict) -> None:
        task_id = task["task_id"]
        deleted = task["is_deleted"]
        group = ttk.Frame(self.body)
        group.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(group, style="TaskCard.TFrame", padding=(13, 10), takefocus=True)
        row.pack(fill="x")
        row.columnconfigure(1, weight=1)
        check = self.checkbox(row, task, lambda: self.app.toggle_task(task, "is_completed"), deleted=deleted)
        check.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 11))
        title = ttk.Label(row, text=task["title"], cursor="hand2", width=1,
                          style="TaskDoneTitle.TLabel" if task["is_completed"] else "TaskTitle.TLabel")
        title.grid(row=0, column=1, sticky="ew")
        wrap_label(title)
        meta = ttk.Frame(row, style="Card.TFrame")
        meta.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        due = ttk.Label(meta, text=self.app.task_dates.label(task), style="Muted.TLabel")
        due.pack(side="left")
        markers = [title, meta, due]
        if task["is_pinned"]:
            pinned = ttk.Label(meta, text="Pinned", style="TaskDue.TLabel")
            pinned.pack(side="left", padx=(7, 0))
            markers.append(pinned)

        def details() -> None:
            self.app.show_task_details(task)

        self.bind_details(row, tuple(markers), details, key=("task", task_id, "details"), card=True)
        commands = [("View details", details)]
        if deleted:
            commands.append(("Restore", lambda: self.app.restore_task(task)))
        else:
            commands.extend([
                ("Unpin" if task["is_pinned"] else "Pin", lambda: self.app.toggle_task(task, "is_pinned")),
                ("Unhide" if task["is_hidden"] else "Hide", lambda: self.app.toggle_task(task, "is_hidden")),
                ("Delete", lambda: self.app.delete_task(task)),
            ])
        more = self.menu_button(row, commands)
        more.grid(row=0, column=3, rowspan=2, padx=(7, 0), sticky="e")
        self.remember_focus(more, ("task", task_id, "menu"))
        children = task["subtasks"]
        if not children:
            return
        done = sum(child["is_completed"] for child in children)
        panel = None

        def show_children() -> None:
            nonlocal panel
            if panel is None:
                panel = ttk.Frame(group, style="SubtaskPanel.TFrame", padding=(12, 4))
                for index, child in enumerate(children):
                    if index:
                        tk.Frame(panel, height=1, background=ttk.Style(panel).lookup("Subtask.TSeparator", "background")).pack(
                            fill="x", padx=(29, 31))
                    self.subtask_row(panel, child, task)
                self.track_children(panel)
            panel.pack(fill="x", padx=(21, 0), pady=(6, 0))

        def progress_icon() -> tk.PhotoImage:
            return self.app.task_icons["collapse" if task_id in self.expanded else "expand"]

        def toggle() -> None:
            if task_id in self.expanded:
                self.expanded.remove(task_id)
                panel.pack_forget()
            else:
                self.expanded.add(task_id)
                show_children()
            progress.configure(image=progress_icon())

        progress = ttk.Button(row, text=f"{done} of {len(children)} done", image=progress_icon(), compound="left",
                              style="ChecklistProgress.TButton", cursor="hand2", command=toggle)
        progress.grid(row=0, column=2, rowspan=2, padx=(9, 0), sticky="e")
        self.controls.append(progress)
        self.remember_focus(progress, ("task", task_id, "expand"))
        if task_id in self.expanded:
            show_children()

    def subtask_row(self, panel: ttk.Frame, child: dict, task: dict) -> None:
        child_id = child["subtask_id"]
        deleted = task["is_deleted"]
        row = ttk.Frame(panel, style="SubtaskRow.TFrame", padding=(0, 6), takefocus=True)
        row.pack(fill="x")
        row.columnconfigure(1, weight=1)
        check = self.checkbox(row, child, lambda: self.app.toggle_subtask(child), child=True, deleted=deleted)
        check.grid(row=0, column=0, sticky="nw", padx=(0, 9))
        title = ttk.Label(row, text=child["title"], style="SubtaskTitle.TLabel", width=1, cursor="hand2")
        title.grid(row=0, column=1, sticky="ew")
        wrap_label(title)
        labels = [title]
        description = " ".join(child["description"].split())
        if description:
            preview = description if len(description) <= 220 else description[:217].rstrip() + "..."
            note = ttk.Label(row, text=preview, style="SubtaskHint.TLabel", width=1)
            note.grid(row=1, column=1, sticky="ew", pady=(2, 0))
            wrap_label(note)
            labels.append(note)

        def details() -> None:
            self.app.show_task_details(child, task)

        self.bind_details(row, tuple(labels), details, key=("subtask", child_id, "details"))
        commands = [("View details", details)]
        if not deleted:
            commands.extend([
                ("Edit subtask", lambda: self.app.edit_subtask(child, task)),
                ("Edit reminder" if child.get("reminder") else "Set reminder",
                 lambda: self.app.manage_reminder(child, "subtask")),
                ("Delete subtask", lambda: self.app.delete_subtask(child)),
            ])
        more = self.menu_button(row, commands, child=True)
        more.grid(row=0, column=2, rowspan=2, padx=(7, 0), sticky="e")
        self.remember_focus(more, ("subtask", child_id, "menu"))
