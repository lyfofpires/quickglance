import tkinter as tk
from tkinter import ttk, messagebox, Scrollbar
import customtkinter as ctk
import pandas as pd
import subprocess
import sys
import threading
import time
import os
import sqlite3
from collections import deque
from datetime import datetime, UTC
import matplotlib # type: ignore
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.dates as mdates
import logging
import queue
import re
import ctypes
from tzlocal import get_localzone

# Fix DPI scaling on Windows
if os.name == 'nt':
    ctypes.windll.shcore.SetProcessDpiAwareness(2)

# Logging configuration
logging.basicConfig(
    filename="network_monitor.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger()

# Device configuration
DEVICES = [
    {"name": "LG2252", "ip": "10.222.200.178"},
    {"name": "LG3202", "ip": "10.222.200.186"},
    {"name": "LG0279", "ip": "10.222.200.222"},
    {"name": "LG0397", "ip": "10.222.200.230"},
    {"name": "LG0473", "ip": "10.222.200.90"},
    {"name": "LG0468", "ip": "10.222.109.14"},
    {"name": "LG4019", "ip": "10.222.109.22"},
    {"name": "LG3914", "ip": "10.222.109.194"},
    {"name": "LG3618", "ip": "10.222.109.6"},
    {"name": "LG3902", "ip": "10.222.109.10"},
    {"name": "LG0740", "ip": "10.222.109.2"},
    {"name": "LG3053", "ip": "10.222.109.26"},
    {"name": "LG0442", "ip": "10.222.76.218"},
    {"name": "LG0121", "ip": "10.222.200.250"},
    {"name": "LG0036", "ip": "10.222.200.6"},
    {"name": "LG4018", "ip": "10.222.73.106"},
    {"name": "LG2020", "ip": "10.222.109.38"},
    {"name": "LG2815", "ip": "10.222.200.122"},
    {"name": "LG2607", "ip": "10.222.200.174"},
    {"name": "LG2577", "ip": "10.222.76.222"},
    {"name": "LG0436", "ip": "10.222.109.222"},
    {"name": "OG1075", "ip": "10.222.200.214"},
    {"name": "LG2885", "ip": "10.222.76.178"},
    {"name": "LG3140", "ip": "10.191.4.42"},
    {"name": "LG2175_C620", "ip": "10.191.4.46"},
    {"name": "LG3526", "ip": "10.191.4.50"},
    {"name": "LG2976", "ip": "10.191.6.18"},
    {"name": "LG2154", "ip": "10.191.6.58"},
    {"name": "LG0939", "ip": "10.191.6.62"},
    {"name": "LG2498", "ip": "10.191.6.66"},
    {"name": "LG0178", "ip": "10.191.6.70"},
    {"name": "LG0854", "ip": "10.191.6.74"},
    {"name": "LG0575", "ip": "10.191.6.78"},
    {"name": "LG0573", "ip": "10.191.6.82"},
    {"name": "LG2180", "ip": "10.191.6.50"},
    {"name": "LG3908", "ip": "10.191.6.2"},
    {"name": "LG0058", "ip": "10.191.4.226"},
    {"name": "LG3822", "ip": "10.191.6.46"}
]

# Database configuration
DB_FILE = "network_monitor.db"
INIT_SCRIPT = """
CREATE TABLE IF NOT EXISTS device_stats (
    timestamp TEXT,
    device_name TEXT,
    ip_address TEXT,
    rtt REAL,
    packet_loss REAL
);
"""

def initialize_database():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(INIT_SCRIPT)
        conn.commit()

initialize_database()

# Data storage
device_history = {
    dev["ip"]: {
        "rtt": deque(maxlen=30),
        "loss": deque(maxlen=30)
    } for dev in DEVICES
}

# GUI communication queue
gui_queue = queue.Queue()

def ping_device(ip_address):
    """Robust ping implementation with cross-platform support"""
    try:
        timeout = 2.5
        command = [
            'ping', 
            '-n' if sys.platform == 'win32' else '-c', '1',
            '-w' if sys.platform == 'win32' else '-W', '2000',
            ip_address
        ]

        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout
        )

        if result.returncode == 0:
            time_match = re.search(r'time[=<>](\d+\.?\d*)\s?ms', result.stdout, re.IGNORECASE)
            if time_match:
                return float(time_match.group(1)), 0
        return None, 100

    except subprocess.TimeoutExpired:
        return None, 100
    except Exception as e:
        logger.error(f"Ping error for {ip_address}: {str(e)}")
        return None, 100

def monitor_devices():
    """Continuous monitoring thread"""
    while True:
        cycle_start = time.time()
        
        for device in DEVICES:
            try:
                ip = device["ip"]
                name = device["name"]
                
                # Get ping results
                rtt, loss = ping_device(ip)
                #timestamp = datetime.utcnow().isoformat(timespec='milliseconds') + 'Z'
                timestamp = datetime.now(UTC).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
                

                # Update local history
                if rtt is not None:
                    device_history[ip]["rtt"].append(rtt)
                device_history[ip]["loss"].append(loss)

                # Update database
                try:
                    with sqlite3.connect(DB_FILE) as conn:
                        conn.execute(
                            "INSERT INTO device_stats VALUES (?,?,?,?,?)",
                            (timestamp, name, ip, rtt, loss)
                        )
                except sqlite3.Error as e:
                    logger.error(f"Database error: {str(e)}")

                # Send GUI update
                gui_queue.put((device, rtt, loss))

            except Exception as e:
                logger.error(f"Device monitoring error ({ip}): {str(e)}")
                continue

        # Maintain 60-second cycle
        cycle_duration = time.time() - cycle_start
        if cycle_duration < 60:
            time.sleep(60 - cycle_duration)

def update_interface():
    """Process GUI updates from queue with improved color coding"""
    while not gui_queue.empty():
        device, rtt, loss = gui_queue.get()
        ip = device["ip"]
        
        # Enhanced color coding based on network impact
        if loss == 0:        # Perfect connection
            color = "#00FF00"  # Bright green
        elif loss <= 0.5:    # Excellent
            color = "#90EE90"  # Light green
        elif loss <= 2:      # Good
            color = "#9ACD32"  # Yellow-green
        elif loss <= 5:      # Noticeable
            color = "#FFD700"  # Gold
        elif loss <= 10:     # Moderate issues
            color = "#FFA500"  # Orange
        elif loss <= 20:     # Significant problems
            color = "#FF4500"  # Orange-red
        elif loss <= 50:     # Severe impairment
            color = "#FF0000"  # Red
        else:                # Connection down
            color = "#8B0000"  # Dark red

        # Update visual elements
        canvas.itemconfig(device["box"], fill=color)
        
        # Calculate average RTT with buffer for missing values
        valid_rtts = [x for x in device_history[ip]["rtt"] if x is not None]
        avg_rtt = sum(valid_rtts)/len(valid_rtts) if valid_rtts else 0
        
        display_rtt = f"{rtt:.1f}" if rtt is not None else "--"
        loss_display = f"{loss:.1f}" if isinstance(loss, float) else f"{loss}"
        
        canvas.itemconfig(device["rtt_text"], 
            text=f"RTT: {display_rtt} ms\n"
                 f"Loss: {loss_display}%\n"
                 f"Avg: {avg_rtt:.1f} ms")

    app.after(100, update_interface)

def plot_device_history():
    """Generate historical packet loss plot with 10-minute intervals"""
    selected = device_combobox.get()
    if not selected:
        messagebox.showwarning("Selection Required", "Please select a device")
        return

    device_ip = next((d["ip"] for d in DEVICES if d["name"] == selected), None)
    if not device_ip:
        messagebox.showwarning("Invalid Device", "Selected device not found")
        return

    try:
        if not os.path.exists(DB_FILE):
            messagebox.showwarning("No Data", "Database file not found")
            return

        with sqlite3.connect(DB_FILE) as conn:
            df = pd.read_sql_query(
                "SELECT timestamp, packet_loss FROM device_stats "
                "WHERE ip_address = ? "
                "AND timestamp >= datetime('now', '-2 days') "
                "ORDER BY timestamp",
                conn,
                params=(device_ip,)
            )

        if df.empty:
            messagebox.showinfo("No Data", "No historical data available for this device")
            return

        # Convert timestamps with proper ISO8601 handling
        df['timestamp'] = pd.to_datetime(
            df['timestamp'], 
            format='ISO8601',
            utc=True
        )
        
        # Convert to local timezone
        local_tz = get_localzone()
        df['timestamp'] = df['timestamp'].dt.tz_convert(local_tz).dt.tz_localize(None)
        df.set_index('timestamp', inplace=True)
        
        # Resample to 10-minute intervals
        resampled = df.resample('10min').mean().reset_index()

        # Clear previous plot
        for widget in plot_frame.winfo_children():
            widget.destroy()

        # Create figure
        fig = plt.Figure(figsize=(12, 5), dpi=100)
        ax = fig.add_subplot(111)
        
        # Plot data
        ax.plot(resampled['timestamp'], resampled['packet_loss'], 
               marker='o', linestyle='-', markersize=4, color='blue')
        
        # Format plot
        ax.set_title(f"10-Minute Packet Loss - {selected}\nLast 48 Hours")
        ax.set_xlabel("Local Time")
        ax.set_ylabel("Packet Loss (%)")
        ax.set_ylim(0, 100)
        ax.grid(True, linestyle='--', alpha=0.7)
        
        # Date formatting
        date_form = mdates.DateFormatter("%m/%d\n%H:%M")
        ax.xaxis.set_major_formatter(date_form)
        fig.autofmt_xdate()

        # Embed in Tkinter
        canvas_plot = FigureCanvasTkAgg(fig, master=plot_frame)
        canvas_plot.draw()
        canvas_plot.get_tk_widget().pack(fill='both', expand=True)
        plot_frame.pack(fill='both', expand=True)

    except Exception as e:
        logger.error(f"Plotting error: {str(e)}")
        messagebox.showerror("Plot Error", f"Failed to generate plot: {str(e)}")

def close_plot():
    """Clean up plot resources"""
    plt.close('all')
    for widget in plot_frame.winfo_children():
        widget.destroy()
    plot_frame.pack_forget()

# GUI initialization
app = ctk.CTk()
app.title("FTTX OLT Healthcheck")
app.geometry("1366x768")
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# =========================
# SQUARE VERSION (UPDATED)
# =========================

# Main canvas setup
main_frame = ctk.CTkFrame(app)
main_frame.pack(expand=True, fill="both")

canvas = tk.Canvas(main_frame, bg="#0f172a", highlightthickness=1)
scrollbar = Scrollbar(main_frame, orient="vertical", command=canvas.yview)
canvas.configure(yscrollcommand=scrollbar.set)

# Device positioning parameters
# Device positioning parameters
CANVAS_WIDTH = 1366
CANVAS_HEIGHT = 768
COLS = 10
DEVICE_SIZE = 50  # width/height of diamond (distance from center to a corner)

HORIZONTAL_PADDING = (1366 - (COLS * (DEVICE_SIZE * 2))) // (COLS + 1) #80
VERTICAL_PADDING = 100
LEFT_PADDING = 10
TEXT_OFFSET = 5  # space between diamond and label

# Calculate total number of rows
total_rows = (len(DEVICES) + COLS - 1) // COLS

# Calculate total height of all rows
total_height = total_rows * DEVICE_SIZE + (total_rows - 1) * VERTICAL_PADDING + TEXT_OFFSET

# Vertical offset to center all rows
y_offset = (CANVAS_HEIGHT - total_height) // 2

for index, device in enumerate(DEVICES):
    row = index // COLS
    col_in_row = index % COLS

    # Count how many devices are in this row
    row_start = row * COLS
    row_end = min(row_start + COLS, len(DEVICES))
    items_in_row = row_end - row_start

    # Calculate width of this row
    row_width = items_in_row * DEVICE_SIZE + (items_in_row - 1) * HORIZONTAL_PADDING

    # Horizontal start for centering
    start_x = (CANVAS_WIDTH - row_width) // 2

    # Center position of diamond
    center_x = start_x + col_in_row * (DEVICE_SIZE + HORIZONTAL_PADDING + LEFT_PADDING) + DEVICE_SIZE // 2
    center_y = y_offset + row * (DEVICE_SIZE + VERTICAL_PADDING) + DEVICE_SIZE // 2

    # Calculate diamond points (top, right, bottom, left)
    points = [
        center_x, center_y - DEVICE_SIZE // 2,  # top
        center_x + DEVICE_SIZE // 2, center_y,  # right
        center_x, center_y + DEVICE_SIZE // 2,  # bottom
        center_x - DEVICE_SIZE // 2, center_y   # left
    ]

    # Shadow effect (slightly offset)
    shadow_points = [x + 2 if i % 2 == 0 else x + 2 for i, x in enumerate(points)]
    canvas.create_polygon(shadow_points, fill="#333333", outline="")

    # Diamond shape
    device["box"] = canvas.create_polygon(points, fill="#4CAF50", outline="", width=2)
    
    # Text inside the diamond
    canvas.create_text(
        center_x,
        center_y,
        text="OLT",   # or device["status"]
        font=("Arial", 12, "bold"),
        fill="black",
        anchor="center"
    )

     # Shadow (draw first)
    canvas.create_text(
        center_x + 2,  # small horizontal offset
        center_y + DEVICE_SIZE // 2 + 22,  # small vertical offset
        text=device["name"],
        font=("Arial", 12, "bold"),
        fill="#0866ff",  # shadow color
        anchor="center"
    )
    

    # Device Name (below diamond)
    
    canvas.create_text(
        center_x,
        center_y + DEVICE_SIZE // 2 + 20,
        text=device["name"],
        font=("Arial", 12, "bold"),
        fill="white",
        anchor="center"
    )

   
    

    # RTT + Loss text
    device["rtt_text"] = canvas.create_text(
        center_x,
        center_y + DEVICE_SIZE // 2 + 60,
        text="Loss: --%\nAvg: -- ms",
        font=("Arial", 8, "bold"),
        fill="gold",
        anchor="center"
    )

# Final canvas update
canvas.update_idletasks()
canvas.configure(scrollregion=canvas.bbox("all"))
canvas.pack(side="left", expand=True, fill="both")
scrollbar.pack(side="right", fill="y")

# Control panel
control_frame = ctk.CTkFrame(app)
control_frame.pack(pady=10, fill="x")

device_combobox = ttk.Combobox(
    control_frame, 
    values=[d["name"] for d in DEVICES],
    state="readonly"
)
device_combobox.pack(side="left", padx=5, expand=True, fill="x")

ctk.CTkButton(
    control_frame, 
    text="Show History",
    command=plot_device_history
).pack(side="left", padx=5)

ctk.CTkButton(
    control_frame, 
    text="Close Plot",
    command=close_plot
).pack(side="left", padx=5)

# Plot frame
plot_frame = ctk.CTkFrame(app)
plot_frame.pack_forget()

# Start monitoring thread
monitor_thread = threading.Thread(target=monitor_devices, daemon=True)
monitor_thread.start()

# Start GUI update loop
app.after(100, update_interface)
app.mainloop()

