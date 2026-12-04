from bisect import bisect_right
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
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


@dataclass(frozen=True)
class ChecklistTheme:
    background: str
    paper: str
    ink: str
    muted: str
    plum: str
    border: str
    lavender: str
    subtasks: str
    peach: str


RowKey = tuple[str, int]
Action = tuple[RowKey, str]
Bounds = tuple[float, float, float, float]


def rounded_points(box: Bounds, radius: float = 9) -> tuple[float, ...]:
    x1, y1, x2, y2 = box
    r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
    return (x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1,
            x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
            x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2,
            x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1)


@dataclass
class PaintedRow:
    tag: str
    stamp: tuple
    top: int
    height: int
    hitboxes: dict[str, Bounds]
    checkbox: int
    completed: bool
    deleted: bool
    progress: int | None = None


class TaskChecklist(ttk.Frame):
    def __init__(self, parent: ttk.Frame, app: "TaskBuddyApp", theme: ChecklistTheme) -> None:
        super().__init__(parent)
        self.app = app
        self.colors = theme
        self.tasks: list[dict] = []
        self.expanded: set[int] = set()
        self.rows: dict[RowKey, PaintedRow] = {}
        self.panels: dict[int, int] = {}
        self.entries: dict[RowKey, tuple[dict, dict | None]] = {}
        self.order: list[RowKey] = []
        self.tops: list[int] = []
        self.actions: list[Action] = []
        self.active: Action | None = None
        self.hover: Action | None = None
        self.pressed: Action | None = None
        self.has_focus = False
        self.busy = False
        self.view = ""
        self.empty = ""
        self.width = 0
        self.total_height = 0
        self.layout_job: str | None = None
        self.menu: tk.Menu | None = None

        def font(size: int, weight: str = "normal") -> tkfont.Font:
            return tkfont.Font(root=self, family=app.ui_font, size=size, weight=weight)

        self.title_font = font(13, "bold")
        self.subtask_font = font(11, "bold")
        self.note_font = font(10)
        self.badge_font = font(9, "bold")
        self.footer_font = font(9)
        self.badge_height = self.badge_font.metrics("linespace") + 6
        self.progress_height = self.badge_height + 4
        self.note_height = self.note_font.metrics("linespace")

        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, background=theme.background, highlightthickness=0, width=1, height=1,
                                yscrollincrement=24, takefocus=False)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(5, 0))
        self.columnconfigure(1, minsize=self.scrollbar.winfo_reqwidth() + 5)
        self.scrollbar_visible = True
        self.canvas.configure(yscrollcommand=self.scroll_changed)
        self.focus_ring = self.canvas.create_polygon(0, 0, 1, 0, 1, 1, fill="", outline=theme.plum,
                                                     smooth=True, state="hidden")
        self.empty_item = self.canvas.create_text(0, 46, anchor="n", justify="center",
                                                  font=self.footer_font, fill=theme.muted, state="hidden")
        self.canvas.bind("<Configure>", self.resize)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Double-Button-1>", self.open_on_double_click)
        self.canvas.bind("<Motion>", self.pointer)
        self.canvas.bind("<Leave>", lambda event: self.set_hover(None))
        self.canvas.bind("<FocusIn>", self.focus_in)
        self.canvas.bind("<FocusOut>", self.focus_out)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self.scroll_wheel)
        for sequence, direction in (("<Tab>", 1), ("<Shift-Tab>", -1), ("<ISO_Left_Tab>", -1)):
            self.canvas.bind(sequence, lambda event, direction=direction: self.step(direction))
        self.canvas.bind("<Up>", lambda event: self.move_row(-1))
        self.canvas.bind("<Down>", lambda event: self.move_row(1))
        self.canvas.bind("<Prior>", lambda event: self.page(-1))
        self.canvas.bind("<Next>", lambda event: self.page(1))
        self.canvas.bind("<Return>", lambda event: self.invoke_focused())
        self.canvas.bind("<space>", lambda event: self.invoke_focused())
        self.canvas.bind("<Shift-F10>", lambda event: self.invoke_menu())

    def resize(self, event: tk.Event) -> None:
        if event.width != self.width:
            self.width = event.width
            if self.layout_job is None:
                self.layout_job = self.after_idle(self.layout_on_idle)

    def layout_on_idle(self) -> None:
        self.layout_job = None
        self.layout()

    def render(self, tasks: list[dict], view: str, empty: str) -> None:
        if view != self.view:
            self.canvas.yview_moveto(0)
            self.active = None
        if bool(tasks) != bool(self.tasks):
            self.canvas.configure(takefocus=bool(tasks))
        self.tasks, self.view, self.empty = tasks, view, empty
        self.layout()

    def layout(self) -> None:
        if self.layout_job is not None:
            self.after_cancel(self.layout_job)
            self.layout_job = None
        if self.width <= 2:
            return
        self.entries.clear()
        self.order.clear()
        self.tops.clear()
        self.actions.clear()
        panels = set()
        y = 0
        for task in self.tasks:
            y += self.layout_row(task, None, y) + 6
            children = task["subtasks"]
            if children and task["task_id"] in self.expanded:
                start = y
                y += 4
                for index, child in enumerate(children):
                    y += self.layout_row(child, task, y, divider=index > 0)
                y += 4
                task_id = task["task_id"]
                panels.add(task_id)
                points = rounded_points((21, start, self.width - 1, y))
                if task_id not in self.panels:
                    panel = self.canvas.create_polygon(*points, fill=self.colors.subtasks, outline="", smooth=True)
                    self.canvas.tag_lower(panel)
                    self.panels[task_id] = panel
                else:
                    self.canvas.coords(self.panels[task_id], *points)
            y += 4

        for key in self.rows.keys() - self.entries.keys():
            self.canvas.delete(self.rows.pop(key).tag)
        for task_id in self.panels.keys() - panels:
            self.canvas.delete(self.panels.pop(task_id))
        if self.tasks:
            self.canvas.itemconfigure(self.empty_item, state="hidden")
        else:
            self.canvas.coords(self.empty_item, self.width / 2, 46)
            self.canvas.itemconfigure(self.empty_item, text=self.empty, state="normal")
        self.total_height = y
        self.canvas.configure(scrollregion=(0, 0, self.width, y))
        if self.active not in self.actions:
            self.active = self.actions[0] if self.has_focus and self.actions else None
        self.set_hover(None)
        self.refresh_focus()

    def layout_row(self, item: dict, parent: dict | None, top: int, *, divider: bool = False) -> int:
        is_subtask = parent is not None
        kind = "subtask" if is_subtask else "task"
        key = (kind, item[kind + "_id"])
        title = item["title"]
        completed = item["is_completed"]
        deleted = (parent if is_subtask else item)["is_deleted"]
        pinned = not is_subtask and item["is_pinned"]
        if is_subtask:
            description = " ".join(item["description"].split())
            note = description if len(description) <= 220 else description[:217].rstrip() + "..."
            progress = ""
        else:
            note = self.app.task_dates.label(item)
            children = item["subtasks"]
            progress = f'{sum(child["is_completed"] for child in children)} of {len(children)} done' if children else ""
        expanded = not is_subtask and item["task_id"] in self.expanded
        stamp = (self.width, title, note, completed, deleted, pinned, progress, expanded, divider)
        row = self.rows.get(key)
        if row is not None and row.stamp == stamp:
            if row.top != top:
                self.canvas.move(row.tag, 0, top - row.top)
                row.top = top
        else:
            tag = f"{kind}:{key[1]}"
            if row is not None:
                self.canvas.delete(tag)
            row = self.draw_row(tag, stamp, top, is_subtask)
            self.rows[key] = row

        self.entries[key] = (item, parent)
        self.tops.append(top)
        self.order.append(key)
        self.actions.extend((key, action) for action in row.hitboxes)
        return row.height

    def draw_row(self, tag: str, stamp: tuple, top: int, is_subtask: bool) -> PaintedRow:
        width, title, note, completed, deleted, pinned, progress, expanded, divider = stamp
        c, color = self.canvas, self.colors
        left, right = (21, width - 1) if is_subtask else (0, width - 1)
        text_x = left + (48 if is_subtask else 52)
        pad_y = 6 if is_subtask else 10
        menu_x = right - 26
        if progress:
            pill_width = self.badge_font.measure(progress) + 38
            pill_right = menu_x - 21
            limit = pill_right - pill_width - 9
        else:
            limit = menu_x - 20
        wrap = max(1, limit - text_x)
        title_y = top + pad_y + int(divider)
        title_item = c.create_text(text_x, title_y, anchor="nw", width=wrap, tags=tag, text=title,
                                   font=self.subtask_font if is_subtask else self.title_font,
                                   fill=color.muted if completed and not is_subtask else color.ink)
        after_title = c.bbox(title_item)[3]
        note_y = after_title + (2 if is_subtask else 3)
        if note:
            label = c.create_text(text_x, note_y, anchor="nw", tags=tag, text=note,
                                  width=wrap if is_subtask else 0, font=self.note_font, fill=color.muted)
            bottom = c.bbox(label)[3]
            if pinned:
                badge_x = c.bbox(label)[2] + 6
                badge_y = note_y + (self.note_height - self.badge_height) / 2
                c.create_rectangle(badge_x, badge_y, badge_x + self.badge_font.measure("Pinned") + 14,
                                   badge_y + self.badge_height, fill=color.peach, outline="", tags=tag)
                c.create_text(badge_x + 7, badge_y + self.badge_height / 2, text="Pinned", anchor="w",
                              font=self.badge_font, fill=color.plum, tags=tag)
                bottom = max(bottom, int(badge_y + self.badge_height))
        else:
            bottom = after_title

        height = max(bottom - top + pad_y, 2 * pad_y + 20)
        if not is_subtask:
            card = c.create_polygon(*rounded_points((left + .5, top + .5, right, top + height)),
                                    fill=color.paper, outline=color.border, smooth=True, tags=tag)
            c.tag_lower(card, title_item)
        elif divider:
            c.create_line(left + 40, top, right - 42, top, fill="#ded1e6", tags=tag)
        hitboxes: dict[str, Bounds] = {"details": (left, 0, right, height)}
        check_x = left + 25
        check_y = pad_y + int(divider) + 10 if is_subtask else height / 2
        check_icon = self.check_icon(completed, deleted, False)
        checkbox = c.create_image(check_x, top + check_y, image=check_icon, tags=tag)
        if not deleted:
            hitboxes["check"] = (check_x - 13, check_y - 13, check_x + 13, check_y + 13)
        mid = height / 2
        pill = None
        if progress:
            pill_x = pill_right - pill_width
            pill_y = mid - self.progress_height / 2
            pill = c.create_rectangle(pill_x, top + pill_y, pill_right, top + pill_y + self.progress_height,
                                      fill=color.border if self.busy else color.lavender, outline="", tags=tag)
            c.create_image(pill_x + 16, top + mid, image=self.app.task_icons["collapse" if expanded else "expand"],
                           tags=tag)
            c.create_text(pill_x + 35, top + mid, text=progress, anchor="w",
                          font=self.badge_font, fill=color.plum, tags=tag)
            hitboxes["progress"] = (pill_x, pill_y, pill_right, pill_y + self.progress_height)
        c.create_image(menu_x, top + mid, image=self.app.task_icons["more"], tags=tag)
        hitboxes["menu"] = (menu_x - 16, mid - 14, menu_x + 16, mid + 14)
        return PaintedRow(tag, stamp, top, height, hitboxes, checkbox, completed, deleted, pill)

    def check_icon(self, completed: bool, deleted: bool, hover: bool) -> tk.PhotoImage:
        if deleted or self.busy:
            name = "locked_done" if completed else "locked_check"
        else:
            name = "done" if completed else "hover_check" if hover else "check"
        return self.app.task_icons[name]

    def set_busy(self, busy: bool) -> None:
        if busy != self.busy:
            self.busy = busy
            for key in self.rows:
                self.style_row(key)
            self.refresh_focus()

    def style_row(self, key: RowKey) -> None:
        row = self.rows.get(key)
        if row is None:
            return
        self.canvas.itemconfigure(row.checkbox,
                                  image=self.check_icon(row.completed, row.deleted, self.hover == (key, "check")))
        if row.progress is not None:
            fill = self.colors.border if self.busy else "#dfcce9" if self.hover == (key, "progress") else self.colors.lavender
            self.canvas.itemconfigure(row.progress, fill=fill)

    def target(self, event: tk.Event) -> Action | None:
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        index = bisect_right(self.tops, y) - 1
        if index < 0:
            return None
        key = self.order[index]
        row = self.rows[key]
        for action, (x1, y1, x2, y2) in reversed(row.hitboxes.items()):
            if x1 <= x <= x2 and y1 <= y - row.top <= y2:
                return key, action
        return None

    def set_hover(self, target: Action | None) -> None:
        if self.hover == target:
            return
        old, self.hover = self.hover, target
        for key in {action[0] for action in (old, target) if action is not None}:
            self.style_row(key)
        self.canvas.configure(cursor="hand2" if target and not self.busy else "")

    def pointer(self, event: tk.Event) -> None:
        self.set_hover(self.target(event))

    def press(self, event: tk.Event) -> str:
        self.pressed = self.target(event)
        if self.pressed is not None:
            self.active = self.pressed
            self.canvas.focus_set()
            self.refresh_focus()
        return "break"

    def release(self, event: tk.Event) -> str:
        action, self.pressed = self.pressed, None
        if action is not None and action[1] != "details" and self.target(event) == action:
            self.invoke(action)
        return "break"

    def open_on_double_click(self, event: tk.Event) -> str:
        self.pressed = None
        target = self.target(event)
        if target is not None and target[1] == "details":
            self.invoke(target)
        return "break"

    def focus_in(self, event: tk.Event) -> None:
        self.has_focus = True
        if self.active is None and self.actions:
            self.active = self.actions[0]
        self.refresh_focus()

    def focus_out(self, event: tk.Event) -> None:
        self.has_focus = False
        self.refresh_focus()

    def bounds(self, action: Action) -> Bounds:
        key, kind = action
        row = self.rows[key]
        x1, y1, x2, y2 = row.hitboxes[kind]
        return x1, y1 + row.top, x2, y2 + row.top

    def refresh_focus(self) -> None:
        if not self.has_focus or not self.active or self.busy:
            self.canvas.itemconfigure(self.focus_ring, state="hidden")
            return
        points = rounded_points(self.bounds(self.active), radius=9 if self.active[1] == "details" else 4)
        self.canvas.coords(self.focus_ring, *points)
        self.canvas.tag_raise(self.focus_ring)
        self.canvas.itemconfigure(self.focus_ring, state="normal")

    def focus_action(self, action: Action) -> str:
        self.active = action
        _, y1, _, y2 = self.bounds(action)
        top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        if y1 < top or y2 > top + height:
            offset = y1 - 8 if y1 < top else y2 - height + 8
            self.canvas.yview_moveto(max(0, offset) / max(1, self.total_height))
        self.refresh_focus()
        return "break"

    def step(self, direction: int) -> str | None:
        if self.active not in self.actions:
            return None
        index = self.actions.index(self.active) + direction
        if 0 <= index < len(self.actions):
            return self.focus_action(self.actions[index])
        self.active = None
        return None

    def move_row(self, direction: int) -> str:
        if self.active:
            index = self.order.index(self.active[0]) + direction
            if 0 <= index < len(self.order):
                return self.focus_action((self.order[index], "details"))
        return "break"

    def invoke_focused(self) -> str:
        if self.active:
            self.invoke(self.active)
        return "break"

    def invoke_menu(self) -> str:
        if self.active:
            self.invoke((self.active[0], "menu"))
        return "break"

    def invoke(self, action: Action) -> None:
        key, kind = action
        if self.busy or key not in self.entries:
            return
        item, parent = self.entries[key]
        if kind == "details":
            self.app.show_task_details(item, parent)
        elif kind == "check":
            if parent is None:
                self.app.toggle_task(item, "is_completed")
            else:
                self.app.toggle_subtask(item)
        elif kind == "progress":
            if item["task_id"] in self.expanded:
                self.expanded.discard(item["task_id"])
            else:
                self.expanded.add(item["task_id"])
            self.layout()
        elif kind == "menu":
            self.open_menu(key, item, parent)

    def open_menu(self, key: RowKey, item: dict, parent: dict | None) -> None:
        if self.menu is None:
            self.menu = self.app.planner_menu(self.canvas)
        menu = self.menu
        menu.delete(0, "end")
        menu.add_command(label="View details", command=lambda: self.app.show_task_details(item, parent))
        if parent is not None:
            if not parent["is_deleted"]:
                menu.add_command(label="Edit subtask", command=lambda: self.app.edit_subtask(item, parent))
                menu.add_command(label="Edit reminder" if item.get("reminder") else "Set reminder",
                                 command=lambda: self.app.manage_reminder(item, "subtask"))
                menu.add_command(label="Delete subtask", command=lambda: self.app.delete_subtask(item))
        elif item["is_deleted"]:
            menu.add_command(label="Restore", command=lambda: self.app.restore_task(item))
        else:
            menu.add_command(label="Unpin" if item["is_pinned"] else "Pin",
                             command=lambda: self.app.toggle_task(item, "is_pinned"))
            menu.add_command(label="Unhide" if item["is_hidden"] else "Hide",
                             command=lambda: self.app.toggle_task(item, "is_hidden"))
            menu.add_command(label="Delete", command=lambda: self.app.delete_task(item))
        x, _, _, y = self.bounds((key, "menu"))
        try:
            menu.tk_popup(int(self.canvas.winfo_rootx() + x - self.canvas.canvasx(0)),
                          int(self.canvas.winfo_rooty() + y - self.canvas.canvasy(0)))
        finally:
            menu.grab_release()

    def scroll_changed(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        visible = float(first) > 0 or float(last) < 1
        if visible != self.scrollbar_visible:
            self.scrollbar_visible = visible
            if visible:
                self.scrollbar.grid()
            else:
                self.scrollbar.grid_remove()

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

    def destroy(self) -> None:
        if self.layout_job is not None:
            self.after_cancel(self.layout_job)
        super().destroy()
