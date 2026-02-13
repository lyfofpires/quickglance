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
    {"name": "AIR-ENT-LEK-SR-PE01", "ip": "10.205.102.49"},
    {"name": "AIR-ENT-SAK-SR-PE01", "ip": "10.205.102.1"},
    {"name": "AIR-ENT-OYIN-N540-PE01", "ip": "10.205.136.113"},
    {"name": "AIR-ENT-RACK-N540-PE01", "ip": "10.205.136.114"},
    {"name": "AIR-ENT-MDXI-N540-PE01", "ip": "10.205.136.115"},
    {"name": "AIR-ENT-IGM-9K1-PE01", "ip": "10.205.136.129"},
    {"name": "AIR-ENT-MED-9K1-PE01", "ip": "10.205.136.225"},
    {"name": "AIR-ENT-ILO-N540-PE01", "ip": "10.205.136.121"},
    {"name": "AIR-ENT-OSH-N540-PE01", "ip": "10.205.136.122"},
    {"name": "AIR-ENT-IBD-SR-PE01", "ip": "10.205.102.169"},
    {"name": "AIR-ENT-ABK-N540-PE01", "ip": "10.205.136.117"},
    {"name": "AIR-ENT-EKI-N540-PE01", "ip": "10.205.136.118"},
    {"name": "AIR-ENT-AKU-N540-PE01", "ip": "10.205.136.119"},
    {"name": "AIR-ENT-BEN-SR-PE01", "ip": "10.205.102.198"},
    {"name": "AIR-ENT-ASA-9K1-PE01", "ip": "10.205.136.1"},
    {"name": "AIR-ENT-WAR-9K1-PE01", "ip": "10.205.136.233"},
    {"name": "AIR-ENT-ENU-SR-PE01", "ip": "10.205.136.35"},
    {"name": "AIR-ENT-PHC-SR-PE01", "ip": "10.205.137.245"},
    {"name": "AIR-ENT-UYO-9K1-PE01", "ip": "10.205.136.49"},
    {"name": "AIR-ENT-CAL-N540-PE01", "ip": "10.205.136.116"},
    {"name": "AIR-ENT-OWR-N540-PE01", "ip": "10.205.136.123"},
    {"name": "AIR-ENT-ABJ-SR-PE01", "ip": "10.205.102.73"},
    {"name": "AIR-ENT-MED-9K1-PE01", "ip": "10.205.136.225"},
    {"name": "AIR-ENT-SOK-M240-PE01", "ip": "10.205.136.177"},
    {"name": "AIR-ENT-JOS-N540-PE01", "ip": "10.205.136.124"},
    {"name": "AIR-ENT-KAN-SR-PE01", "ip": "10.205.102.136"},
    {"name": "AIR-ENT-KAD-9K1-PE01", "ip": "10.205.136.65"},
    {"name": "AIR-ENT-BAU-9K1-PE01", "ip": "10.205.136.81"},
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
        canvas.itemconfig(device["circle"], fill=color)
        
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
app.title("Airtel Enterprise MPLS Healthcheck")
app.geometry("1366x768")
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Main canvas setup
main_frame = ctk.CTkFrame(app)
main_frame.pack(expand=True, fill="both")

canvas = tk.Canvas(main_frame, bg="black", highlightthickness=0)
scrollbar = Scrollbar(main_frame, orient="vertical", command=canvas.yview)
canvas.configure(yscrollcommand=scrollbar.set)

# Device positioning parameters
COLS = 7
CIRCLE_RADIUS = 25
HORIZONTAL_PADDING = 120 #(1366 - (COLS * (CIRCLE_RADIUS * 2))) // (COLS + 1)
#LEFT_PADDING = 50
VERTICAL_PADDING = 100
TEXT_OFFSET = 10

# Draw device elements
for index, device in enumerate(DEVICES):
    row = index // COLS
    col = index % COLS
    x = col * (CIRCLE_RADIUS * 2 + HORIZONTAL_PADDING) + HORIZONTAL_PADDING
    y = row * (CIRCLE_RADIUS * 2 + VERTICAL_PADDING) + VERTICAL_PADDING

    # Shadow effect
    canvas.create_oval(
        x + 2, y + 2,
        x + CIRCLE_RADIUS * 2 + 2, y + CIRCLE_RADIUS * 2 + 2,
        fill="#333333", outline=""
    )

     #Status circle
    device["circle"] = canvas.create_oval(
        x, y,
        x + CIRCLE_RADIUS * 2, y + CIRCLE_RADIUS * 2,
        fill="lightgray",
        outline="black",
        width=2
    )

    # Center coordinates
    center_x = x + CIRCLE_RADIUS
    center_y = y + CIRCLE_RADIUS

    # Text inside circle
    canvas.create_text(
        center_x,
        center_y,
        text="PE",   # or device["status"]
        font=("Arial", 12, "bold"),
        fill="black",
        anchor="center"
    )

    

    # Text labels
    canvas.create_text(
        x + CIRCLE_RADIUS + TEXT_OFFSET, 
        y + CIRCLE_RADIUS * 2 + 20,
        text=device["name"], 
        font=("Arial", 10, "bold"), 
        fill="gold", 
        anchor="center"
    )
    
    device["rtt_text"] = canvas.create_text(
        x + CIRCLE_RADIUS + TEXT_OFFSET, 
        y + CIRCLE_RADIUS * 2 + 60,
        text="RTT: -- ms\nLoss: --%\nAvg: -- ms", 
        font=("Arial", 8, "bold"), 
        fill="white", 
        anchor="center"
    )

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

