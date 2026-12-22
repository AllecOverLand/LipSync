import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from moviepy.editor import VideoFileClip
import os
import threading
import time

class VideoCutterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Video Clip Cutter")
        self.root.geometry("600x400")
        self.root.resizable(False, False)

        # Variables
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.start_time = tk.StringVar(value="0")
        self.end_time = tk.StringVar(value="0")
        self.video_duration = 0
        self.video = None

        # GUI Elements
        self.create_widgets()

    def create_widgets(self):
        # Input Video Section
        tk.Label(self.root, text="Input Video:", font=("Arial", 12)).grid(row=0, column=0, padx=10, pady=5, sticky="w")
        tk.Entry(self.root, textvariable=self.input_path, width=50, state="readonly").grid(row=1, column=0, padx=10, pady=5)
        tk.Button(self.root, text="Browse", command=self.browse_input).grid(row=1, column=1, padx=5, pady=5)

        # Output Video Section
        tk.Label(self.root, text="Output Video:", font=("Arial", 12)).grid(row=2, column=0, padx=10, pady=5, sticky="w")
        tk.Entry(self.root, textvariable=self.output_path, width=50, state="readonly").grid(row=3, column=0, padx=10, pady=5)
        tk.Button(self.root, text="Browse", command=self.browse_output).grid(row=3, column=1, padx=5, pady=5)

        # Duration Info
        self.duration_label = tk.Label(self.root, text="Video Duration: Not loaded", font=("Arial", 10))
        self.duration_label.grid(row=4, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        # Time Selection
        tk.Label(self.root, text="Start Time (seconds):", font=("Arial", 12)).grid(row=5, column=0, padx=10, pady=5, sticky="w")
        tk.Entry(self.root, textvariable=self.start_time, width=10).grid(row=5, column=1, padx=5, pady=5, sticky="w")

        tk.Label(self.root, text="End Time (seconds):", font=("Arial", 12)).grid(row=6, column=0, padx=10, pady=5, sticky="w")
        tk.Entry(self.root, textvariable=self.end_time, width=10).grid(row=6, column=1, padx=5, pady=5, sticky="w")

        # Progress Bar
        self.progress = ttk.Progressbar(self.root, length=500, mode="determinate")
        self.progress.grid(row=7, column=0, columnspan=2, padx=10, pady=10)

        # Status Label
        self.status_label = tk.Label(self.root, text="Ready", font=("Arial", 10))
        self.status_label.grid(row=8, column=0, columnspan=2, padx=10, pady=5)

        # Cut Button
        self.cut_button = tk.Button(self.root, text="Cut Video", command=self.start_cutting, font=("Arial", 12), bg="#4CAF50", fg="white")
        self.cut_button.grid(row=9, column=0, columnspan=2, pady=20)

    def browse_input(self):
        file_path = filedialog.askopenfilename(filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv")])
        if file_path:
            self.input_path.set(file_path)
            self.load_video_info(file_path)

    def browse_output(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4 files", "*.mp4")])
        if file_path:
            self.output_path.set(file_path)

    def load_video_info(self, file_path):
        try:
            self.video = VideoFileClip(file_path)
            self.video_duration = self.video.duration
            self.duration_label.config(text=f"Video Duration: {self.video_duration:.2f} seconds")
            self.end_time.set(str(self.video_duration))
            self.status_label.config(text="Video loaded successfully")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load video: {e}")
            self.input_path.set("")
            self.duration_label.config(text="Video Duration: Not loaded")

    def validate_inputs(self):
        if not self.input_path.get() or not self.output_path.get():
            messagebox.showerror("Error", "Please select input and output video files.")
            return False
        try:
            start = float(self.start_time.get())
            end = float(self.end_time.get())
            if start < 0 or end > self.video_duration or start >= end:
                messagebox.showerror("Error", f"Invalid times. Start must be >= 0, end <= {self.video_duration:.2f}, and start < end.")
                return False
        except ValueError:
            messagebox.showerror("Error", "Start and end times must be valid numbers.")
            return False
        return True

    def start_cutting(self):
        if not self.validate_inputs():
            return
        # Disable button and start cutting in a separate thread
        self.root.config(cursor="wait")
        self.progress["value"] = 0
        self.status_label.config(text="Cutting video...")
        self.cut_button.config(state="disabled")
        threading.Thread(target=self.cut_video, daemon=True).start()

    def reset_progress(self):
        self.progress["value"] = 0

    def reset_cursor(self):
        self.root.config(cursor="")

    def enable_cut_button(self):
        self.cut_button.config(state="normal")

    def show_success(self):
        messagebox.showinfo("Success", "Video clip saved successfully!")
        self.status_label.config(text="Ready")

    def show_error(self, error_msg):
        messagebox.showerror("Error", f"Failed to cut video: {error_msg}")
        self.status_label.config(text="Error occurred")

    def cut_video(self):
        try:
            start_time = float(self.start_time.get())
            end_time = float(self.end_time.get())
            clip = self.video.subclip(start_time, end_time)

            # Simulate progress (moviepy doesn't provide real-time progress)
            for i in range(100):
                time.sleep(0.1)  # Adjust based on estimated processing time
                self.progress["value"] = i + 1
                self.root.update()

            clip.write_videofile(self.output_path.get(), codec="libx264", audio_codec="aac")
            clip.close()
            self.video.close()
            self.root.after(0, self.show_success)
        except Exception as e:
            self.root.after(0, lambda: self.show_error(str(e)))
        finally:
            self.root.after(0, self.reset_progress)
            self.root.after(0, self.reset_cursor)
            self.root.after(0, self.enable_cut_button)

if __name__ == "__main__":
    root = tk.Tk()
    app = VideoCutterApp(root)
    root.mainloop()