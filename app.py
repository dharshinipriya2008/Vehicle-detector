
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk
from ultralytics import YOLO
import cv2
import ctypes
import sqlite3
import csv
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)

# ==========================================
# THEME
# ==========================================

BG = "#0B1220"
SIDEBAR = "#111C2E"
CARD = "#162338"
CARD2 = "#1B2B42"
CYAN = "#22D3EE"
WHITE = "#F1F5F9"
MUTED = "#94A3B8"
GREEN = "#4ADE80"
RED = "#F87171"
YELLOW = "#FACC15"

DB_NAME = "vehicle_history.db"

VEHICLE_CLASSES = {
    1: "Bicycle",
    2: "Car",
    3: "Motorcycle",
    5: "Bus",
    7: "Truck"
}

DENSITY_LEVELS = [
    "No Vehicles",
    "Low",
    "Moderate",
    "High",
    "Very High"
]

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


# ==========================================
# TRAFFIC DENSITY CLASSIFICATION
# ==========================================

def classify_traffic_density(vehicle_count):

    if vehicle_count == 0:
        return "No Vehicles"

    elif 1 <= vehicle_count <= 5:
        return "Low"

    elif 6 <= vehicle_count <= 15:
        return "Moderate"

    elif 16 <= vehicle_count <= 30:
        return "High"

    else:
        return "Very High"


def density_color(density):

    colors_map = {
        "No Vehicles": MUTED,
        "Low": GREEN,
        "Moderate": CYAN,
        "High": YELLOW,
        "Very High": RED,
        "Unknown": MUTED
    }

    return colors_map.get(density, MUTED)


# ==========================================
# DATABASE
# ==========================================

def create_history_table():

    with sqlite3.connect(DB_NAME) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS detection_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                detected_at TEXT NOT NULL,
                image_name TEXT NOT NULL,
                cars INTEGER NOT NULL DEFAULT 0,
                bikes INTEGER NOT NULL DEFAULT 0,
                result TEXT NOT NULL,
                bicycles INTEGER NOT NULL DEFAULT 0,
                buses INTEGER NOT NULL DEFAULT 0,
                trucks INTEGER NOT NULL DEFAULT 0,
                traffic_density TEXT NOT NULL DEFAULT 'Unknown'
            )
        """)

        existing_columns = {
            row[1] for row in
            conn.execute(
                "PRAGMA table_info(detection_records)"
            ).fetchall()
        }

        new_columns = {
            "bicycles": "INTEGER NOT NULL DEFAULT 0",
            "buses": "INTEGER NOT NULL DEFAULT 0",
            "trucks": "INTEGER NOT NULL DEFAULT 0",
            "traffic_density": (
                "TEXT NOT NULL DEFAULT 'Unknown'"
            )
        }

        for column, definition in new_columns.items():

            if column not in existing_columns:

                conn.execute(
                    f"""
                    ALTER TABLE detection_records
                    ADD COLUMN {column} {definition}
                    """
                )


def normalize_history_record(row):

    row = list(row)

    # Automatically calculate density for older records.
    if len(row) >= 9 and row[8] == "Unknown":

        try:
            total = sum(int(value) for value in row[2:7])
            row[8] = classify_traffic_density(total)

        except (ValueError, TypeError):
            row[8] = "Unknown"

    return tuple(row)


def get_all_history():

    with sqlite3.connect(DB_NAME) as conn:

        rows = conn.execute("""
            SELECT detected_at, image_name, cars, bikes,
                   bicycles, buses, trucks, result,
                   traffic_density
            FROM detection_records
            ORDER BY id DESC
        """).fetchall()

    return [
        normalize_history_record(row)
        for row in rows
    ]


def get_all_history_with_ids():

    with sqlite3.connect(DB_NAME) as conn:

        rows = conn.execute("""
            SELECT id, detected_at, image_name, cars, bikes,
                   bicycles, buses, trucks, result,
                   traffic_density
            FROM detection_records
            ORDER BY id DESC
        """).fetchall()

    output = []

    for row in rows:

        record_id = row[0]
        record = normalize_history_record(row[1:])

        output.append((record_id, record))

    return output


def save_history_record(record):

    with sqlite3.connect(DB_NAME) as conn:

        conn.execute("""
            INSERT INTO detection_records
            (
                detected_at,
                image_name,
                cars,
                bikes,
                bicycles,
                buses,
                trucks,
                result,
                traffic_density
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, record)


create_history_table()


# ==========================================
# MAIN WINDOW
# ==========================================

root = tk.Tk()
root.title("SafePath AI | Vehicle Intelligence")
root.geometry("1350x850")
root.minsize(1050, 700)
root.configure(bg=BG)


# ==========================================
# YOLO MODEL
# ==========================================

try:

    model = YOLO("yolo11n.pt")

except Exception as e:

    messagebox.showerror(
        "Model Error",
        str(e),
        parent=root
    )

    root.destroy()
    raise


# ==========================================
# GLOBAL VARIABLES
# ==========================================

history_data = get_all_history()

confidence_value = 0.35

original_photo = None
detected_photo = None

page_frames = {}
nav_buttons = {}


def calculate_totals():

    records = get_all_history()

    return {
        "cars": sum(int(row[2]) for row in records),
        "bikes": sum(int(row[3]) for row in records),
        "bicycles": sum(int(row[4]) for row in records),
        "buses": sum(int(row[5]) for row in records),
        "trucks": sum(int(row[6]) for row in records)
    }


totals = calculate_totals()

cars_count = totals["cars"]
bikes_count = totals["bikes"]
bicycles_count = totals["bicycles"]
buses_count = totals["buses"]
trucks_count = totals["trucks"]

total_detections = sum(totals.values())


# ==========================================
# TREEVIEW STYLE
# ==========================================

style = ttk.Style()
style.theme_use("clam")

style.configure(
    "Treeview",
    background=CARD,
    foreground=WHITE,
    fieldbackground=CARD,
    rowheight=38,
    font=("Segoe UI", 9)
)

style.configure(
    "Treeview.Heading",
    background=CARD2,
    foreground=CYAN,
    font=("Segoe UI", 9, "bold")
)

style.map(
    "Treeview",
    background=[("selected", "#164E63")],
    foreground=[("selected", WHITE)]
)


# ==========================================
# MAIN LAYOUT
# ==========================================

sidebar = tk.Frame(root, bg=SIDEBAR, width=250)
sidebar.pack(side="left", fill="y")
sidebar.pack_propagate(False)

content = tk.Frame(root, bg=BG)
content.pack(side="right", fill="both", expand=True)


# ==========================================
# SIDEBAR BRANDING
# ==========================================

tk.Label(
    sidebar,
    text="SAFEPATH AI",
    font=("Segoe UI", 18, "bold"),
    bg=SIDEBAR,
    fg=CYAN
).pack(anchor="w", padx=22, pady=(30, 4))

tk.Label(
    sidebar,
    text="VEHICLE INTELLIGENCE",
    font=("Segoe UI", 8, "bold"),
    bg=SIDEBAR,
    fg=MUTED
).pack(anchor="w", padx=24, pady=(0, 35))

tk.Label(
    sidebar,
    text="MAIN MENU",
    font=("Segoe UI", 9, "bold"),
    bg=SIDEBAR,
    fg=MUTED
).pack(anchor="w", padx=22, pady=8)


# ==========================================
# HEADER
# ==========================================

header = tk.Frame(content, bg=BG)
header.pack(fill="x", padx=30, pady=(25, 10))

header_title = tk.Label(
    header,
    text="Overview",
    font=("Segoe UI", 23, "bold"),
    bg=BG,
    fg=WHITE
)
header_title.pack(anchor="w")

header_subtitle = tk.Label(
    header,
    text="AI-powered vehicle monitoring system",
    font=("Segoe UI", 10),
    bg=BG,
    fg=MUTED
)
header_subtitle.pack(anchor="w", pady=5)

page_container = tk.Frame(content, bg=BG)
page_container.pack(
    fill="both",
    expand=True,
    padx=25,
    pady=10
)


# ==========================================
# COMMON FUNCTIONS
# ==========================================

def create_page(name):

    frame = tk.Frame(page_container, bg=BG)
    page_frames[name] = frame

    return frame


def create_card(parent, title, value, color):

    card = tk.Frame(
        parent,
        bg=CARD,
        padx=12,
        pady=14
    )

    tk.Label(
        card,
        text=title,
        font=("Segoe UI", 9, "bold"),
        bg=CARD,
        fg=MUTED
    ).pack(anchor="w")

    value_label = tk.Label(
        card,
        text=value,
        font=("Segoe UI", 22, "bold"),
        bg=CARD,
        fg=color
    )

    value_label.pack(anchor="w", pady=(8, 0))

    return card, value_label


def create_section_title(parent, title, subtitle=""):

    tk.Label(
        parent,
        text=title,
        font=("Segoe UI", 14, "bold"),
        bg=BG,
        fg=WHITE
    ).pack(anchor="w", pady=(5, 5))

    if subtitle:

        tk.Label(
            parent,
            text=subtitle,
            font=("Segoe UI", 9),
            bg=BG,
            fg=MUTED
        ).pack(anchor="w", pady=(0, 12))


def get_latest_density():

    records = get_all_history()

    if records:
        return records[0][8]

    return "No data yet"


def update_all_stats():

    global cars_count, bikes_count, bicycles_count
    global buses_count, trucks_count, total_detections

    current = calculate_totals()

    cars_count = current["cars"]
    bikes_count = current["bikes"]
    bicycles_count = current["bicycles"]
    buses_count = current["buses"]
    trucks_count = current["trucks"]

    total_detections = sum(current.values())

    total_value.config(text=str(total_detections))
    car_value.config(text=str(cars_count))
    bike_value.config(text=str(bikes_count))
    bicycle_value.config(text=str(bicycles_count))
    bus_value.config(text=str(buses_count))
    truck_value.config(text=str(trucks_count))

    if "density_value" in globals():

        latest = get_latest_density()

        density_value.config(
            text=latest,
            fg=density_color(latest)
        )


def update_detection_stats():

    d_total_value.config(text=str(total_detections))
    d_car_value.config(text=str(cars_count))
    d_bike_value.config(text=str(bikes_count))
    d_bicycle_value.config(text=str(bicycles_count))
    d_bus_value.config(text=str(buses_count))
    d_truck_value.config(text=str(trucks_count))


# ==========================================
# OVERVIEW PAGE
# ==========================================

overview_page = create_page("Overview")

create_section_title(
    overview_page,
    "System Overview",
    "Vehicle detection performance summary"
)

overview_stats = tk.Frame(overview_page, bg=BG)
overview_stats.pack(fill="x", pady=12)

total_card, total_value = create_card(
    overview_stats,
    "TOTAL VEHICLES",
    str(total_detections),
    CYAN
)

car_card, car_value = create_card(
    overview_stats,
    "CARS",
    str(cars_count),
    GREEN
)

bike_card, bike_value = create_card(
    overview_stats,
    "MOTORCYCLES",
    str(bikes_count),
    CYAN
)

bicycle_card, bicycle_value = create_card(
    overview_stats,
    "BICYCLES",
    str(bicycles_count),
    YELLOW
)

bus_card, bus_value = create_card(
    overview_stats,
    "BUSES",
    str(buses_count),
    GREEN
)

truck_card, truck_value = create_card(
    overview_stats,
    "TRUCKS",
    str(trucks_count),
    CYAN
)

for card in [
    total_card,
    car_card,
    bike_card,
    bicycle_card,
    bus_card,
    truck_card
]:

    card.pack(
        side="left",
        fill="both",
        expand=True,
        padx=3
    )


overview_info = tk.Frame(
    overview_page,
    bg=CARD,
    padx=22,
    pady=20
)

overview_info.pack(fill="x", pady=15)

tk.Label(
    overview_info,
    text="AI MODEL STATUS",
    font=("Segoe UI", 12, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w")

tk.Label(
    overview_info,
    text="●  YOLO ONLINE - READY",
    font=("Segoe UI", 11, "bold"),
    bg=CARD,
    fg=GREEN
).pack(anchor="w", pady=12)

tk.Label(
    overview_info,
    text="Supported classes: Bicycle, Car, Motorcycle, Bus and Truck",
    font=("Segoe UI", 10),
    bg=CARD,
    fg=MUTED
).pack(anchor="w")


# Traffic density overview panel

density_overview_card = tk.Frame(
    overview_page,
    bg=CARD,
    padx=22,
    pady=16
)

density_overview_card.pack(fill="x", pady=5)

tk.Label(
    density_overview_card,
    text="LATEST TRAFFIC DENSITY",
    font=("Segoe UI", 10, "bold"),
    bg=CARD,
    fg=MUTED
).pack(anchor="w")

density_value = tk.Label(
    density_overview_card,
    text=get_latest_density(),
    font=("Segoe UI", 22, "bold"),
    bg=CARD,
    fg=density_color(get_latest_density())
)

density_value.pack(anchor="w", pady=6)

tk.Label(
    density_overview_card,
    text="Estimated using the number of vehicles detected in the latest uploaded image.",
    font=("Segoe UI", 9),
    bg=CARD,
    fg=MUTED
).pack(anchor="w")


def open_detection():
    show_page("Vehicle Detection")


tk.Button(
    overview_info,
    text="START VEHICLE DETECTION  →",
    command=open_detection,
    bg="#0891B2",
    fg=WHITE,
    activebackground=CYAN,
    activeforeground=BG,
    font=("Segoe UI", 10, "bold"),
    relief="flat",
    padx=18,
    pady=11,
    cursor="hand2"
).pack(anchor="w", pady=(20, 0))


# ==========================================
# ANALYTICS DASHBOARD
# ==========================================

analytics_page = create_page("Analytics Dashboard")

create_section_title(
    analytics_page,
    "Analytics Dashboard",
    "Visual summary of saved vehicle detection records"
)

analytics_stats = tk.Frame(analytics_page, bg=BG)
analytics_stats.pack(fill="x", pady=10)

analytics_total_card, analytics_total_value = create_card(
    analytics_stats,
    "TOTAL VEHICLES",
    "0",
    CYAN
)

analytics_car_card, analytics_car_value = create_card(
    analytics_stats,
    "TOTAL CARS",
    "0",
    GREEN
)

analytics_bike_card, analytics_bike_value = create_card(
    analytics_stats,
    "TOTAL MOTORCYCLES",
    "0",
    CYAN
)

for card in [
    analytics_total_card,
    analytics_car_card,
    analytics_bike_card
]:

    card.pack(
        side="left",
        fill="both",
        expand=True,
        padx=5
    )


analytics_charts = tk.Frame(analytics_page, bg=BG)
analytics_charts.pack(
    fill="both",
    expand=True,
    pady=10
)

vehicle_chart_card = tk.Frame(
    analytics_charts,
    bg=CARD,
    padx=14,
    pady=14
)

vehicle_chart_card.pack(
    side="left",
    fill="both",
    expand=True,
    padx=5
)

activity_chart_card = tk.Frame(
    analytics_charts,
    bg=CARD,
    padx=14,
    pady=14
)

activity_chart_card.pack(
    side="left",
    fill="both",
    expand=True,
    padx=5
)

tk.Label(
    vehicle_chart_card,
    text="VEHICLE CATEGORY COMPARISON",
    font=("Segoe UI", 10, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w", pady=(0, 8))

tk.Label(
    activity_chart_card,
    text="RECENT DETECTION ACTIVITY",
    font=("Segoe UI", 10, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w", pady=(0, 8))

vehicle_chart = tk.Canvas(
    vehicle_chart_card,
    bg=CARD,
    height=230,
    highlightthickness=0
)

vehicle_chart.pack(fill="both", expand=True)

activity_chart = tk.Canvas(
    activity_chart_card,
    bg=CARD,
    height=230,
    highlightthickness=0
)

activity_chart.pack(fill="both", expand=True)


# Density distribution panel

density_distribution_card = tk.Frame(
    analytics_page,
    bg=CARD,
    padx=14,
    pady=12
)

density_distribution_card.pack(
    fill="x",
    pady=(0, 8)
)

tk.Label(
    density_distribution_card,
    text="TRAFFIC DENSITY DISTRIBUTION",
    font=("Segoe UI", 10, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w", pady=(0, 10))


density_distribution_frame = tk.Frame(
    density_distribution_card,
    bg=CARD
)

density_distribution_frame.pack(fill="x")

density_distribution_labels = {}

density_display_names = [
    ("No Vehicles", "NO VEHICLES", MUTED),
    ("Low", "LOW", GREEN),
    ("Moderate", "MODERATE", CYAN),
    ("High", "HIGH", YELLOW),
    ("Very High", "VERY HIGH", RED)
]

for density, display_name, color in density_display_names:

    item = tk.Frame(
        density_distribution_frame,
        bg=CARD,
        padx=6
    )

    item.pack(
        side="left",
        fill="both",
        expand=True
    )

    tk.Label(
        item,
        text=display_name,
        font=("Segoe UI", 8, "bold"),
        bg=CARD,
        fg=MUTED
    ).pack(anchor="w")

    value_label = tk.Label(
        item,
        text="0",
        font=("Segoe UI", 17, "bold"),
        bg=CARD,
        fg=color
    )

    value_label.pack(anchor="w", pady=5)

    density_distribution_labels[density] = value_label


analytics_footer = tk.Frame(analytics_page, bg=BG)
analytics_footer.pack(fill="x", pady=(4, 8))

analytics_status = tk.Label(
    analytics_footer,
    text="Based on saved detection history",
    font=("Segoe UI", 9),
    bg=BG,
    fg=MUTED
)

analytics_status.pack(side="left")


# ==========================================
# CHART FUNCTION
# ==========================================

def draw_bar_chart(canvas, labels, values, bar_colors):

    canvas.delete("all")
    canvas.update_idletasks()

    width = max(canvas.winfo_width(), 300)
    height = max(canvas.winfo_height(), 220)

    left = 42
    right = width - 18
    top = 18
    bottom = height - 42

    chart_height = bottom - top

    max_value = max(values) if values else 0
    scale_max = max(max_value, 1)

    for i in range(5):

        y = bottom - (chart_height * i / 4)

        canvas.create_line(
            left,
            y,
            right,
            y,
            fill="#263B54"
        )

        canvas.create_text(
            left - 8,
            y,
            text=str(int(scale_max * i / 4)),
            fill=MUTED,
            anchor="e",
            font=("Segoe UI", 8)
        )

    count = max(len(values), 1)

    slot = (right - left) / count
    bar_width = min(40, slot * 0.55)

    for index, (label, value) in enumerate(
        zip(labels, values)
    ):

        x_center = left + slot * (index + 0.5)

        bar_height = chart_height * value / scale_max

        y_top = bottom - bar_height

        if value > 0:

            canvas.create_rectangle(
                x_center - bar_width / 2,
                y_top,
                x_center + bar_width / 2,
                bottom,
                fill=bar_colors[index % len(bar_colors)],
                outline=""
            )

        canvas.create_text(
            x_center,
            max(y_top - 12, top + 5),
            text=str(value),
            fill=WHITE,
            font=("Segoe UI", 9, "bold")
        )

        canvas.create_text(
            x_center,
            bottom + 18,
            text=label,
            fill=MUTED,
            font=("Segoe UI", 8)
        )


# ==========================================
# UPDATE ANALYTICS
# ==========================================

def update_analytics():

    records = get_all_history()

    totals_now = calculate_totals()

    total_vehicles = sum(totals_now.values())

    analytics_total_value.config(
        text=str(total_vehicles)
    )

    analytics_car_value.config(
        text=str(totals_now["cars"])
    )

    analytics_bike_value.config(
        text=str(totals_now["bikes"])
    )

    category_labels = [
        "Bike",
        "Car",
        "Moto",
        "Bus",
        "Truck"
    ]

    category_values = [
        totals_now["bicycles"],
        totals_now["cars"],
        totals_now["bikes"],
        totals_now["buses"],
        totals_now["trucks"]
    ]

    draw_bar_chart(
        vehicle_chart,
        category_labels,
        category_values,
        [YELLOW, GREEN, CYAN, GREEN, RED]
    )

    daily_counts = {}

    for row in records:

        try:

            detected_date = datetime.strptime(
                row[0],
                "%d-%m-%Y %H:%M:%S"
            ).strftime("%d %b")

            vehicle_count = sum(
                int(value) for value in row[2:7]
            )

            daily_counts[detected_date] = (
                daily_counts.get(detected_date, 0)
                + vehicle_count
            )

        except (ValueError, TypeError):
            continue

    recent_days = list(daily_counts.items())[:7]
    recent_days.reverse()

    if recent_days:

        labels = [
            item[0] for item in recent_days
        ]

        values = [
            item[1] for item in recent_days
        ]

    else:

        labels = ["No data"]
        values = [0]

    draw_bar_chart(
        activity_chart,
        labels,
        values,
        [CYAN]
    )

    # Traffic density distribution

    density_counts = {
        density: 0
        for density in DENSITY_LEVELS
    }

    for record in records:

        density = record[8]

        if density in density_counts:
            density_counts[density] += 1

    for density, value_label in density_distribution_labels.items():

        value_label.config(
            text=str(density_counts[density])
        )

    analytics_status.config(
        text=(
            f"Showing {len(records)} saved image analysis records"
            " | Density based on detected vehicle count"
        )
    )


tk.Button(
    analytics_footer,
    text="REFRESH ANALYTICS",
    command=update_analytics,
    font=("Segoe UI", 9, "bold"),
    bg="#0891B2",
    fg=WHITE,
    activebackground=CYAN,
    activeforeground=BG,
    relief="flat",
    padx=16,
    pady=9,
    cursor="hand2"
).pack(side="right")


# ==========================================
# VEHICLE DETECTION PAGE
# ==========================================

detection_page = create_page("Vehicle Detection")

create_section_title(
    detection_page,
    "Vehicle Detection",
    "Upload an image to identify five vehicle categories"
)

stats_frame = tk.Frame(detection_page, bg=BG)
stats_frame.pack(fill="x", pady=10)

d_total_card, d_total_value = create_card(
    stats_frame,
    "TOTAL",
    str(total_detections),
    CYAN
)

d_car_card, d_car_value = create_card(
    stats_frame,
    "CARS",
    str(cars_count),
    GREEN
)

d_bike_card, d_bike_value = create_card(
    stats_frame,
    "MOTORCYCLES",
    str(bikes_count),
    CYAN
)

d_bicycle_card, d_bicycle_value = create_card(
    stats_frame,
    "BICYCLES",
    str(bicycles_count),
    YELLOW
)

d_bus_card, d_bus_value = create_card(
    stats_frame,
    "BUSES",
    str(buses_count),
    GREEN
)

d_truck_card, d_truck_value = create_card(
    stats_frame,
    "TRUCKS",
    str(trucks_count),
    CYAN
)

for card in [
    d_total_card,
    d_car_card,
    d_bike_card,
    d_bicycle_card,
    d_bus_card,
    d_truck_card
]:

    card.pack(
        side="left",
        fill="both",
        expand=True,
        padx=3
    )


upload_card = tk.Frame(
    detection_page,
    bg=CARD,
    padx=18,
    pady=15
)

upload_card.pack(fill="x", pady=12)

tk.Label(
    upload_card,
    text="IMAGE INPUT",
    font=("Segoe UI", 12, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w")

tk.Label(
    upload_card,
    text="Select a JPG, JPEG or PNG image.",
    font=("Segoe UI", 9),
    bg=CARD,
    fg=MUTED
).pack(anchor="w", pady=5)

status_label = tk.Label(
    upload_card,
    text="Ready for image upload",
    font=("Segoe UI", 10, "bold"),
    bg=CARD,
    fg=CYAN,
    wraplength=900,
    justify="left"
)

status_label.pack(anchor="w", pady=7)


# ==========================================
# IMAGE PREVIEW
# ==========================================

preview_frame = tk.Frame(detection_page, bg=BG)

preview_frame.pack(
    fill="both",
    expand=True,
    pady=8
)


def create_preview(parent, title):

    card = tk.Frame(
        parent,
        bg=CARD,
        padx=12,
        pady=12
    )

    tk.Label(
        card,
        text=title,
        font=("Segoe UI", 11, "bold"),
        bg=CARD,
        fg=WHITE
    ).pack(anchor="w", pady=(0, 10))

    image_label = tk.Label(
        card,
        text="No image uploaded",
        bg="#0F1B2D",
        fg=MUTED,
        font=("Segoe UI", 10)
    )

    image_label.pack(
        fill="both",
        expand=True
    )

    return card, image_label


original_card, original_box = create_preview(
    preview_frame,
    "ORIGINAL IMAGE"
)

result_card, result_box = create_preview(
    preview_frame,
    "AI DETECTION RESULT"
)

original_card.pack(
    side="left",
    fill="both",
    expand=True,
    padx=5
)

result_card.pack(
    side="left",
    fill="both",
    expand=True,
    padx=5
)


# ==========================================
# VEHICLE DETECTION FUNCTION
# ==========================================

def upload_image():

    global original_photo, detected_photo, history_data

    file_path = filedialog.askopenfilename(
        parent=root,
        filetypes=[
            ("Image Files", "*.jpg *.jpeg *.png")
        ]
    )

    if not file_path:
        return

    status_label.config(
        text="Analysing image with YOLO...",
        fg=YELLOW
    )

    root.update_idletasks()

    try:

        results = model.predict(
            source=file_path,
            classes=list(VEHICLE_CLASSES.keys()),
            conf=confidence_value,
            verbose=False
        )

        result = results[0]

        original = Image.open(
            file_path
        ).convert("RGB")

        original.thumbnail(
            (520, 390),
            Image.Resampling.LANCZOS
        )

        original_photo = ImageTk.PhotoImage(original)

        original_box.config(
            image=original_photo,
            text=""
        )

        annotated = result.plot()

        annotated = cv2.cvtColor(
            annotated,
            cv2.COLOR_BGR2RGB
        )

        output = Image.fromarray(annotated)

        output.thumbnail(
            (520, 390),
            Image.Resampling.LANCZOS
        )

        detected_photo = ImageTk.PhotoImage(output)

        result_box.config(
            image=detected_photo,
            text=""
        )

        counts = {
            "Bicycle": 0,
            "Car": 0,
            "Motorcycle": 0,
            "Bus": 0,
            "Truck": 0
        }

        detected_names = []

        for box in result.boxes:

            class_id = int(box.cls[0])

            confidence = float(box.conf[0]) * 100

            vehicle_name = VEHICLE_CLASSES.get(class_id)

            if vehicle_name:

                counts[vehicle_name] += 1

                detected_names.append(
                    f"{vehicle_name} ({confidence:.1f}%)"
                )

        found_bicycles = counts["Bicycle"]
        found_cars = counts["Car"]
        found_bikes = counts["Motorcycle"]
        found_buses = counts["Bus"]
        found_trucks = counts["Truck"]

        found_total = sum(counts.values())

        # Traffic density classification

        traffic_density = classify_traffic_density(
            found_total
        )

        if found_total > 0:

            result_text = ", ".join(detected_names)

        else:

            result_text = "No supported vehicle detected"

        status_label.config(
            text=(
                f"Detection complete | "
                f"Vehicles: {found_total} | "
                f"Density: {traffic_density} | "
                f"{result_text}"
            ),
            fg=density_color(traffic_density)
        )

        detected_time = datetime.now().strftime(
            "%d-%m-%Y %H:%M:%S"
        )

        record = (
            detected_time,
            os.path.basename(file_path),
            found_cars,
            found_bikes,
            found_bicycles,
            found_buses,
            found_trucks,
            result_text,
            traffic_density
        )

        save_history_record(record)

        history_data = get_all_history()

        update_all_stats()

        update_detection_stats()

        update_analytics()

        refresh_history()

    except Exception as e:

        messagebox.showerror(
            "Detection Error",
            str(e),
            parent=root
        )

        status_label.config(
            text="Detection failed",
            fg=RED
        )


tk.Button(
    upload_card,
    text="+  UPLOAD IMAGE",
    command=upload_image,
    font=("Segoe UI", 10, "bold"),
    bg="#0891B2",
    fg=WHITE,
    activebackground=CYAN,
    activeforeground=BG,
    relief="flat",
    padx=20,
    pady=10,
    cursor="hand2"
).pack(anchor="e", pady=5)


# ==========================================
# HISTORY PAGE
# ==========================================

history_page = create_page("Detection History")

create_section_title(
    history_page,
    "Detection History",
    "Search, filter and review saved vehicle detection records"
)


# ==========================================
# HISTORY FILTER VARIABLES
# ==========================================

search_var = tk.StringVar()
date_var = tk.StringVar()
category_var = tk.StringVar(value="All")


# ==========================================
# HISTORY FILTER UI
# ==========================================

history_filter_frame = tk.Frame(
    history_page,
    bg=CARD,
    padx=12,
    pady=12
)

history_filter_frame.pack(
    fill="x",
    pady=(5, 10)
)

tk.Label(
    history_filter_frame,
    text="SEARCH IMAGE",
    font=("Segoe UI", 8, "bold"),
    bg=CARD,
    fg=MUTED
).grid(
    row=0,
    column=0,
    sticky="w",
    padx=5
)

search_entry = tk.Entry(
    history_filter_frame,
    textvariable=search_var,
    font=("Segoe UI", 10),
    bg="#0F1B2D",
    fg=WHITE,
    insertbackground=WHITE,
    relief="flat",
    width=22
)

search_entry.grid(
    row=1,
    column=0,
    padx=5,
    pady=7,
    ipady=7
)

tk.Label(
    history_filter_frame,
    text="DATE (DD-MM-YYYY)",
    font=("Segoe UI", 8, "bold"),
    bg=CARD,
    fg=MUTED
).grid(
    row=0,
    column=1,
    sticky="w",
    padx=5
)

date_entry = tk.Entry(
    history_filter_frame,
    textvariable=date_var,
    font=("Segoe UI", 10),
    bg="#0F1B2D",
    fg=WHITE,
    insertbackground=WHITE,
    relief="flat",
    width=18
)

date_entry.grid(
    row=1,
    column=1,
    padx=5,
    pady=7,
    ipady=7
)

tk.Label(
    history_filter_frame,
    text="VEHICLE CATEGORY",
    font=("Segoe UI", 8, "bold"),
    bg=CARD,
    fg=MUTED
).grid(
    row=0,
    column=2,
    sticky="w",
    padx=5
)

category_dropdown = ttk.Combobox(
    history_filter_frame,
    textvariable=category_var,
    values=[
        "All",
        "Bicycle",
        "Car",
        "Motorcycle",
        "Bus",
        "Truck"
    ],
    state="readonly",
    width=16,
    font=("Segoe UI", 9)
)

category_dropdown.grid(
    row=1,
    column=2,
    padx=5,
    pady=7,
    ipady=5
)


# ==========================================
# HISTORY STATUS
# ==========================================

history_status = tk.Label(
    history_page,
    text="",
    font=("Segoe UI", 9),
    bg=BG,
    fg=MUTED
)

history_status.pack(
    anchor="w",
    pady=(0, 5)
)


# ==========================================
# HISTORY TABLE
# ==========================================

history_table_frame = tk.Frame(
    history_page,
    bg=CARD
)

history_table_frame.pack(
    fill="both",
    expand=True,
    pady=10
)

columns = (
    "Time",
    "Image",
    "Cars",
    "Motorcycles",
    "Bicycles",
    "Buses",
    "Trucks",
    "Result",
    "Traffic Density"
)

history_table = ttk.Treeview(
    history_table_frame,
    columns=columns,
    show="headings",
    selectmode="browse"
)

for col in columns:

    history_table.heading(
        col,
        text=col
    )

    history_table.column(
        col,
        width=95,
        anchor="center"
    )

history_table.column("Image", width=120)
history_table.column("Result", width=220)
history_table.column("Traffic Density", width=115)

history_scroll = ttk.Scrollbar(
    history_table_frame,
    orient="vertical",
    command=history_table.yview
)

history_table.configure(
    yscrollcommand=history_scroll.set
)

history_table.pack(
    side="left",
    fill="both",
    expand=True,
    padx=8,
    pady=8
)

history_scroll.pack(
    side="right",
    fill="y"
)


# ==========================================
# DISPLAY HISTORY RECORDS
# ==========================================

def display_history_records(records):

    for item in history_table.get_children():
        history_table.delete(item)

    for record_id, record in records:

        history_table.insert(
            "",
            "end",
            iid=str(record_id),
            values=record
        )


def refresh_history():

    global history_data

    records = get_all_history_with_ids()

    history_data = get_all_history()

    display_history_records(records)

    history_status.config(
        text=f"Total saved records: {len(records)}"
    )


# ==========================================
# SEARCH AND FILTER
# ==========================================

def apply_history_filters():

    search_text = search_var.get().strip().lower()

    selected_date = date_var.get().strip()

    selected_category = category_var.get()

    if selected_date:

        try:

            datetime.strptime(
                selected_date,
                "%d-%m-%Y"
            )

        except ValueError:

            messagebox.showwarning(
                "Invalid Date",
                "Enter date in DD-MM-YYYY format.\nExample: 18-12-2026",
                parent=root
            )

            return

    records = get_all_history_with_ids()

    filtered_records = []

    category_indexes = {
        "Bicycle": 4,
        "Car": 2,
        "Motorcycle": 3,
        "Bus": 5,
        "Truck": 6
    }

    for record_id, record in records:

        detected_time = str(record[0])

        image_name = str(record[1]).lower()

        if search_text and search_text not in image_name:
            continue

        if selected_date:

            if not detected_time.startswith(selected_date):
                continue

        if selected_category != "All":

            category_index = category_indexes[
                selected_category
            ]

            if int(record[category_index]) <= 0:
                continue

        filtered_records.append(
            (record_id, record)
        )

    display_history_records(filtered_records)

    history_status.config(
        text=f"Showing {len(filtered_records)} matching records"
    )


def reset_history_filters():

    search_var.set("")
    date_var.set("")
    category_var.set("All")

    refresh_history()


# ==========================================
# DELETE SELECTED HISTORY RECORD
# ==========================================

def delete_selected_history():

    selected_items = history_table.selection()

    if not selected_items:

        messagebox.showwarning(
            "Select Record",
            "Please select a history record to delete.",
            parent=root
        )

        return

    record_id = int(selected_items[0])

    selected_values = history_table.item(
        selected_items[0],
        "values"
    )

    image_name = selected_values[1]

    confirm = messagebox.askyesno(
        "Confirm Delete",
        f"Are you sure you want to delete this record?\n\n"
        f"Image: {image_name}",
        parent=root
    )

    if not confirm:
        return

    try:

        with sqlite3.connect(DB_NAME) as conn:

            cursor = conn.execute(
                "DELETE FROM detection_records WHERE id = ?",
                (record_id,)
            )

            if cursor.rowcount == 0:

                messagebox.showwarning(
                    "Record Not Found",
                    "This history record no longer exists.",
                    parent=root
                )

                refresh_history()
                return

        update_all_stats()

        update_detection_stats()

        update_analytics()

        if (
            search_var.get().strip()
            or date_var.get().strip()
            or category_var.get() != "All"
        ):

            apply_history_filters()

        else:

            refresh_history()

        messagebox.showinfo(
            "Delete Successful",
            "Selected history record deleted successfully.",
            parent=root
        )

    except Exception as e:

        messagebox.showerror(
            "Delete Error",
            str(e),
            parent=root
        )


# ==========================================
# FILTER BUTTONS
# ==========================================

filter_button_frame = tk.Frame(
    history_filter_frame,
    bg=CARD
)

filter_button_frame.grid(
    row=1,
    column=3,
    columnspan=2,
    padx=5
)

tk.Button(
    filter_button_frame,
    text="SEARCH",
    command=apply_history_filters,
    font=("Segoe UI", 9, "bold"),
    bg="#0891B2",
    fg=WHITE,
    activebackground=CYAN,
    activeforeground=BG,
    relief="flat",
    padx=14,
    pady=8,
    cursor="hand2"
).pack(side="left", padx=3)

tk.Button(
    filter_button_frame,
    text="RESET",
    command=reset_history_filters,
    font=("Segoe UI", 9, "bold"),
    bg="#334155",
    fg=WHITE,
    activebackground="#475569",
    activeforeground=WHITE,
    relief="flat",
    padx=14,
    pady=8,
    cursor="hand2"
).pack(side="left", padx=3)


# ==========================================
# HISTORY EXPORT ACTIONS
# ==========================================

history_actions = tk.Frame(
    history_page,
    bg=BG
)

history_actions.pack(
    fill="x",
    pady=(5, 0)
)


tk.Button(
    history_actions,
    text="DELETE SELECTED",
    command=delete_selected_history,
    font=("Segoe UI", 10, "bold"),
    bg="#991B1B",
    fg=WHITE,
    activebackground=RED,
    activeforeground=WHITE,
    relief="flat",
    padx=18,
    pady=10,
    cursor="hand2"
).pack(
    side="left",
    padx=5,
    pady=(0, 8)
)


# ==========================================
# CSV EXPORT
# ==========================================

def export_history_csv():

    records = get_all_history()

    if not records:

        messagebox.showinfo(
            "No History",
            "There are no detection records to export.",
            parent=root
        )

        return

    default_name = (
        "vehicle_detection_report_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".csv"
    )

    save_path = filedialog.asksaveasfilename(
        parent=root,
        title="Export Detection History",
        defaultextension=".csv",
        initialfile=default_name,
        filetypes=[("CSV files", "*.csv")]
    )

    if not save_path:
        return

    try:

        with open(
            save_path,
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as csv_file:

            writer = csv.writer(csv_file)

            writer.writerow([
                "Date & Time",
                "Image Name",
                "Cars",
                "Motorcycles",
                "Bicycles",
                "Buses",
                "Trucks",
                "Detection Result",
                "Traffic Density"
            ])

            writer.writerows(records)

        messagebox.showinfo(
            "Export Successful",
            "CSV report exported successfully.",
            parent=root
        )

    except Exception as e:

        messagebox.showerror(
            "Export Error",
            str(e),
            parent=root
        )


# ==========================================
# PDF EXPORT
# ==========================================

def export_history_pdf():

    records = get_all_history()

    if not records:

        messagebox.showinfo(
            "No History",
            "There are no detection records to export.",
            parent=root
        )

        return

    default_name = (
        "vehicle_detection_report_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".pdf"
    )

    save_path = filedialog.asksaveasfilename(
        parent=root,
        title="Export PDF Report",
        defaultextension=".pdf",
        initialfile=default_name,
        filetypes=[("PDF files", "*.pdf")]
    )

    if not save_path:
        return

    try:

        total_cars = sum(
            int(row[2]) for row in records
        )

        total_bikes = sum(
            int(row[3]) for row in records
        )

        total_bicycles = sum(
            int(row[4]) for row in records
        )

        total_buses = sum(
            int(row[5]) for row in records
        )

        total_trucks = sum(
            int(row[6]) for row in records
        )

        total_vehicles = (
            total_cars
            + total_bikes
            + total_bicycles
            + total_buses
            + total_trucks
        )

        doc = SimpleDocTemplate(
            save_path,
            pagesize=landscape(A4),
            rightMargin=25,
            leftMargin=25,
            topMargin=35,
            bottomMargin=35
        )

        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=21,
            textColor=colors.HexColor("#0891B2"),
            alignment=TA_CENTER,
            spaceAfter=10
        )

        subtitle_style = ParagraphStyle(
            "ReportSubtitle",
            parent=styles["Normal"],
            fontSize=9,
            textColor=colors.HexColor("#64748B"),
            alignment=TA_CENTER,
            spaceAfter=18
        )

        story = [

            Paragraph(
                "SAFEPATH AI",
                title_style
            ),

            Paragraph(
                "VEHICLE DETECTION REPORT",
                subtitle_style
            ),

            Paragraph(
                "Generated on: "
                + datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
                styles["Normal"]
            ),

            Spacer(1, 18)
        ]

        summary_data = [

            [
                "TOTAL",
                "CARS",
                "MOTORCYCLES",
                "BICYCLES",
                "BUSES",
                "TRUCKS"
            ],

            [
                str(total_vehicles),
                str(total_cars),
                str(total_bikes),
                str(total_bicycles),
                str(total_buses),
                str(total_trucks)
            ]
        ]

        summary_table = Table(
            summary_data,
            colWidths=[
                120, 120, 120, 120, 120, 120
            ]
        )

        summary_table.setStyle(TableStyle([

            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.HexColor("#164E63")
            ),

            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white
            ),

            (
                "BACKGROUND",
                (0, 1),
                (-1, 1),
                colors.HexColor("#E0F2FE")
            ),

            (
                "TEXTCOLOR",
                (0, 1),
                (-1, 1),
                colors.HexColor("#0F172A")
            ),

            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            ),

            (
                "FONTNAME",
                (0, 1),
                (-1, 1),
                "Helvetica-Bold"
            ),

            (
                "FONTSIZE",
                (0, 0),
                (-1, -1),
                9
            ),

            (
                "ALIGN",
                (0, 0),
                (-1, -1),
                "CENTER"
            ),

            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.5,
                colors.HexColor("#CBD5E1")
            ),

            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                10
            ),

            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                10
            )

        ]))

        story.append(summary_table)

        story.append(Spacer(1, 22))

        story.append(
            Paragraph(
                "DETECTION HISTORY",
                styles["Heading2"]
            )
        )

        story.append(Spacer(1, 8))

        table_data = [[
            "Date & Time",
            "Image Name",
            "Cars",
            "Motorcycles",
            "Bicycles",
            "Buses",
            "Trucks",
            "Detection Result",
            "Density"
        ]]

        for row in records:

            table_data.append([
                str(value) for value in row
            ])

        history_pdf_table = Table(
            table_data,
            colWidths=[
                75,
                85,
                35,
                55,
                45,
                35,
                35,
                220,
                65
            ],
            repeatRows=1
        )

        history_pdf_table.setStyle(TableStyle([

            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.HexColor("#164E63")
            ),

            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white
            ),

            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold"
            ),

            (
                "FONTSIZE",
                (0, 0),
                (-1, -1),
                6
            ),

            (
                "BACKGROUND",
                (0, 1),
                (-1, -1),
                colors.HexColor("#F1F5F9")
            ),

            (
                "TEXTCOLOR",
                (0, 1),
                (-1, -1),
                colors.HexColor("#0F172A")
            ),

            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.4,
                colors.HexColor("#CBD5E1")
            ),

            (
                "ALIGN",
                (2, 1),
                (6, -1),
                "CENTER"
            ),

            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE"
            ),

            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [
                    colors.white,
                    colors.HexColor("#EAF2F8")
                ]
            ),

            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                7
            ),

            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                7
            )

        ]))

        story.append(history_pdf_table)

        story.append(Spacer(1, 20))

        story.append(
            Paragraph(
                "Traffic density is an approximate image-based "
                "classification using detected vehicle counts. "
                "It is not a calibrated real-world traffic measurement.",
                styles["Normal"]
            )
        )

        story.append(Spacer(1, 10))

        story.append(
            Paragraph(
                "Report generated by SafePath AI Vehicle Intelligence System.",
                styles["Italic"]
            )
        )

        doc.build(story)

        messagebox.showinfo(
            "PDF Export Successful",
            "PDF report created successfully!\n\n" + save_path,
            parent=root
        )

    except Exception as e:

        messagebox.showerror(
            "PDF Export Error",
            str(e),
            parent=root
        )


# ==========================================
# EXPORT BUTTONS
# ==========================================

tk.Button(
    history_actions,
    text="↓  EXPORT CSV",
    command=export_history_csv,
    font=("Segoe UI", 10, "bold"),
    bg="#0891B2",
    fg=WHITE,
    activebackground=CYAN,
    activeforeground=BG,
    relief="flat",
    padx=18,
    pady=10,
    cursor="hand2"
).pack(
    side="right",
    padx=5,
    pady=(0, 8)
)

tk.Button(
    history_actions,
    text="↓  EXPORT PDF",
    command=export_history_pdf,
    font=("Segoe UI", 10, "bold"),
    bg="#166534",
    fg=WHITE,
    activebackground=GREEN,
    activeforeground=BG,
    relief="flat",
    padx=18,
    pady=10,
    cursor="hand2"
).pack(
    side="right",
    padx=5,
    pady=(0, 8)
)


# ==========================================
# SETTINGS PAGE
# ==========================================

settings_page = create_page("Settings")

create_section_title(
    settings_page,
    "Application Settings",
    "Manage AI detection preferences"
)

model_card = tk.Frame(
    settings_page,
    bg=CARD,
    padx=22,
    pady=20
)

model_card.pack(fill="x", pady=10)

tk.Label(
    model_card,
    text="AI MODEL INFORMATION",
    font=("Segoe UI", 12, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w")

tk.Label(
    model_card,
    text="Model: YOLO11 Nano",
    font=("Segoe UI", 10),
    bg=CARD,
    fg=CYAN
).pack(anchor="w", pady=(15, 5))

tk.Label(
    model_card,
    text="Detection classes: Bicycle, Car, Motorcycle, Bus and Truck",
    font=("Segoe UI", 10),
    bg=CARD,
    fg=MUTED
).pack(anchor="w", pady=5)

tk.Label(
    model_card,
    text="Inference mode: Image Upload",
    font=("Segoe UI", 10),
    bg=CARD,
    fg=MUTED
).pack(anchor="w", pady=5)


# ==========================================
# TRAFFIC DENSITY INFORMATION
# ==========================================

density_settings_card = tk.Frame(
    settings_page,
    bg=CARD,
    padx=22,
    pady=18
)

density_settings_card.pack(fill="x", pady=10)

tk.Label(
    density_settings_card,
    text="TRAFFIC DENSITY CLASSIFICATION",
    font=("Segoe UI", 12, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w", pady=(0, 10))

density_rules = [
    ("0 vehicles", "No Vehicles", MUTED),
    ("1 - 5 vehicles", "Low", GREEN),
    ("6 - 15 vehicles", "Moderate", CYAN),
    ("16 - 30 vehicles", "High", YELLOW),
    ("Above 30 vehicles", "Very High", RED)
]

for vehicle_range, density_name, color in density_rules:

    row = tk.Frame(
        density_settings_card,
        bg=CARD
    )

    row.pack(fill="x", pady=4)

    tk.Label(
        row,
        text=vehicle_range,
        font=("Segoe UI", 10),
        bg=CARD,
        fg=MUTED,
        width=25,
        anchor="w"
    ).pack(side="left")

    tk.Label(
        row,
        text=density_name,
        font=("Segoe UI", 10, "bold"),
        bg=CARD,
        fg=color
    ).pack(side="left")


tk.Label(
    density_settings_card,
    text=(
        "Note: Density is a rough image-based estimate using "
        "the number of detected vehicles. It does not measure "
        "actual road congestion or traffic speed."
    ),
    font=("Segoe UI", 9),
    bg=CARD,
    fg=MUTED,
    wraplength=850,
    justify="left"
).pack(anchor="w", pady=(12, 0))


# ==========================================
# CONFIDENCE SETTINGS
# ==========================================

confidence_card = tk.Frame(
    settings_page,
    bg=CARD,
    padx=22,
    pady=20
)

confidence_card.pack(fill="x", pady=10)

tk.Label(
    confidence_card,
    text="CONFIDENCE THRESHOLD",
    font=("Segoe UI", 12, "bold"),
    bg=CARD,
    fg=WHITE
).pack(anchor="w")

confidence_display = tk.Label(
    confidence_card,
    text="35%",
    font=("Segoe UI", 17, "bold"),
    bg=CARD,
    fg=CYAN
)

confidence_display.pack(anchor="w", pady=8)


def change_confidence(value):

    global confidence_value

    confidence_value = float(value) / 100

    confidence_display.config(
        text=f"{int(float(value))}%"
    )


confidence_slider = tk.Scale(
    confidence_card,
    from_=10,
    to=90,
    orient="horizontal",
    command=change_confidence,
    bg=CARD,
    fg=WHITE,
    troughcolor="#263B54",
    activebackground=CYAN,
    highlightthickness=0,
    length=400
)

confidence_slider.set(35)

confidence_slider.pack(anchor="w")

tk.Label(
    confidence_card,
    text="Higher threshold requires greater model confidence.",
    font=("Segoe UI", 9),
    bg=CARD,
    fg=MUTED
).pack(anchor="w", pady=5)


# ==========================================
# NAVIGATION
# ==========================================

menu_items = [
    ("Overview", "▦"),
    ("Vehicle Detection", "◉"),
    ("Analytics Dashboard", "▥"),
    ("Detection History", "▤"),
    ("Settings", "⚙")
]


def show_page(name):

    if name not in page_frames:
        return

    for frame in page_frames.values():
        frame.pack_forget()

    page_frames[name].pack(
        fill="both",
        expand=True
    )

    header_title.config(text=name)

    subtitles = {

        "Overview":
            "AI-powered vehicle monitoring system",

        "Vehicle Detection":
            "Upload and analyse vehicle images",

        "Analytics Dashboard":
            "Visualise saved vehicle detection statistics",

        "Detection History":
            "Search and review saved image analysis records",

        "Settings":
            "Configure AI detection preferences"
    }

    header_subtitle.config(
        text=subtitles[name]
    )

    for item, button in nav_buttons.items():

        if item == name:

            button.config(
                bg="#1B3048",
                fg=CYAN
            )

        else:

            button.config(
                bg=SIDEBAR,
                fg=MUTED
            )

    if name == "Overview":

        update_all_stats()

    elif name == "Vehicle Detection":

        update_all_stats()

        update_detection_stats()

    elif name == "Analytics Dashboard":

        update_analytics()

    elif name == "Detection History":

        refresh_history()


# ==========================================
# SIDEBAR BUTTONS
# ==========================================

for name, icon in menu_items:

    btn = tk.Button(
        sidebar,
        text=f"  {icon}    {name}",
        font=("Segoe UI", 10, "bold"),
        bg=SIDEBAR,
        fg=MUTED,
        activebackground="#1B3048",
        activeforeground=CYAN,
        relief="flat",
        bd=0,
        anchor="w",
        padx=14,
        pady=14,
        cursor="hand2",
        command=lambda n=name: show_page(n)
    )

    btn.pack(
        fill="x",
        padx=10,
        pady=3
    )

    nav_buttons[name] = btn


# ==========================================
# SIDEBAR STATUS
# ==========================================

tk.Frame(
    sidebar,
    bg="#26364B",
    height=1
).pack(
    fill="x",
    padx=18,
    pady=22
)

tk.Label(
    sidebar,
    text="AI MODEL STATUS",
    font=("Segoe UI", 9, "bold"),
    bg=SIDEBAR,
    fg=MUTED
).pack(
    anchor="w",
    padx=22
)

tk.Label(
    sidebar,
    text="●  YOLO ONLINE",
    font=("Segoe UI", 10, "bold"),
    bg=SIDEBAR,
    fg=GREEN
).pack(
    anchor="w",
    padx=22,
    pady=12
)

tk.Label(
    sidebar,
    text="SafePath AI\nVehicle Monitoring System",
    font=("Segoe UI", 9),
    bg=SIDEBAR,
    fg=MUTED,
    justify="left"
).pack(
    side="bottom",
    anchor="w",
    padx=22,
    pady=25
)


# ==========================================
# FOOTER
# ==========================================

tk.Label(
    content,
    text="SAFEPATH AI  |  YOLO VEHICLE INTELLIGENCE",
    font=("Segoe UI", 8),
    bg=BG,
    fg=MUTED
).pack(pady=10)


# ==========================================
# START APPLICATION
# ==========================================

show_page("Overview")

root.mainloop()
