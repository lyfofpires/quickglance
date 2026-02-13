import customtkinter as ctk
import subprocess
import threading
import time

# Initialize the CustomTkinter GUI
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")  # Set theme to dark blue

# Predefined device names and IPs
devices = {
    "NOKIA_IBADAN": "10.205.102.169",
    "NOKIA_LEKKI": "10.205.102.49",
    "NOKIA_SAKA": "10.205.102.1",
    "NOKIA_BENIN": "10.205.102.198",
    "NOKIA_PHC": "10.205.137.245",
    "NOKIA_ABUJA": "10.205.102.73",
    "NOKIA_KANO": "10.205.102.136",
    "NOKIA_ENUGU": "10.205.136.35"
}

class SNMPGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Quick Interface Index SNMP Walk ")
        self.geometry("500x400")
        
        # Dropdown for Device Selection
        self.device_label = ctk.CTkLabel(self, text="Select Device:")
        self.device_label.pack(pady=(10, 0))
        
        self.device_var = ctk.StringVar(value=list(devices.keys())[0])  # Default selection
        self.device_dropdown = ctk.CTkComboBox(self, values=list(devices.keys()), variable=self.device_var)
        self.device_dropdown.pack(pady=5)
        
        # Input for Search Keyword
        self.keyword_label = ctk.CTkLabel(self, text="Search Keyword:")
        self.keyword_label.pack(pady=(10, 0))
        self.keyword_entry = ctk.CTkEntry(self, width=300)
        self.keyword_entry.pack(pady=5)
        
        # Buttons aligned horizontally
        self.button_frame = ctk.CTkFrame(self)
        self.button_frame.pack(pady=10)
        
        self.search_button = ctk.CTkButton(self.button_frame, text="Search", command=self.start_search)
        self.search_button.grid(row=0, column=0, padx=5)
        
        self.stop_button = ctk.CTkButton(self.button_frame, text="Stop", command=self.stop_search, fg_color="red")
        self.stop_button.grid(row=0, column=1, padx=5)
        
        self.clear_button = ctk.CTkButton(self.button_frame, text="Clear", command=self.clear_output)
        self.clear_button.grid(row=0, column=2, padx=5)
        
        # Output Box
        self.output_box = ctk.CTkTextbox(self, height=200, wrap="word")
        self.output_box.pack(padx=10, pady=10, fill="both", expand=True)
        
        # Progress Bar
        self.progress_bar = ctk.CTkProgressBar(self, mode="determinate")
        self.progress_bar.pack(pady=10, fill="x")
        self.progress_bar.set(0)
        
        self.searching = False
    
    def start_search(self):
        device_name = self.device_var.get()
        device_ip = devices[device_name]  # Get the corresponding IP
        search_keyword = self.keyword_entry.get().strip()
        
        if not search_keyword:
            self.output_box.insert("end", "\n[ERROR] Please enter a search keyword!\n")
            return
        
        self.searching = True
        self.progress_bar.set(0)
        
        # Run SNMP search in a separate thread
        thread = threading.Thread(target=self.run_snmp_search, args=(device_ip, search_keyword))
        thread.start()
    
    def run_snmp_search(self, device_ip, search_keyword):
        command = (
            f'ssh -p 49999 enterprise@10.205.103.43 "/usr/bin/snmpwalk -v 2c -c ETNP2629Nig@592 {device_ip} '
            f'1.3.6.1.4.1.6527.3.1.2.4.3.2.1.5 | /bin/grep -P \\"{search_keyword}\\""'
        )
        
        try:
            process = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            
            progress = 0
            while process.poll() is None:
                if not self.searching:
                    process.terminate()
                    break
                progress = min(progress + 5, 100)  # Increment progress gradually
                self.progress_bar.set(progress / 100)
                self.update_idletasks()
                time.sleep(0.5)  # Adjust speed based on actual execution
            
            output, error = process.communicate()
            
            if self.searching:
                if error:
                    self.output_box.insert("end", f"\n[ERROR] {error}\n")
                else:
                    self.output_box.insert("end", f"\n{output}\n")
                self.progress_bar.set(1)
        except Exception as e:
            self.output_box.insert("end", f"\n[ERROR] {str(e)}\n")
    
    def stop_search(self):
        self.searching = False
        self.output_box.insert("end", "\n[INFO] Search Stopped!\n")
        self.progress_bar.set(0)
    
    def clear_output(self):
        self.output_box.delete("1.0", "end")

if __name__ == "__main__":
    app = SNMPGUI()
    app.mainloop()
