import os
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import keyfile  # Ensure this file contains your OpenAI API key
import numpy as np
import requests  # Use requests instead of openai for API calls
import yt_dlp
from moviepy.editor import VideoFileClip

openai_api_key = keyfile.OpenAikey


def sanitize_filename(name):
    # Remove invalid characters from filename
    return re.sub(r'[\\/*?:"<>|]', "", name)


def download_youtube_video(url):
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
        'outtmpl': 'videos/%(title)s.mp4',
        'noplaylist': True,
        'merge_output_format': 'mp4',
        'postprocessors': [{
            'key': 'FFmpegMetadata',
        }],
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info_dict = ydl.extract_info(url, download=True)
            video_title = info_dict.get('title', None)
            safe_title = sanitize_filename(video_title)
            file_name = f"videos/{safe_title}.mp4"
            return video_title, file_name
        except Exception as e:
            print(f"An error occurred: {e}")
            return None, None


def download_youtube_audio(url):
    destination = "audio"
    ydl_opts = {
        'format': 'bestaudio[ext=m4a]/bestaudio',
        'outtmpl': f'{destination}/%(title)s.%(ext)s',
        'noplaylist': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info_dict = ydl.extract_info(url, download=True)
            video_title = info_dict.get('title', None)
            safe_title = sanitize_filename(video_title)
            file_path = os.path.join(destination, f"{safe_title}.mp3")
            print(f"Downloaded: {safe_title}.mp3")
            return video_title, file_path
        except Exception as e:
            print(f"An error occurred: {e}")
            return None, None


def audio_from_mp4(mp4_file_path):
    # Extract the base name and directory of the MP4 file
    base_name = os.path.basename(mp4_file_path)
    dir_name = os.path.dirname(mp4_file_path)

    # Change the file extension from .mp4 to .mp3
    mp3_file_name = os.path.splitext(base_name)[0] + '.mp3'
    mp3_file_path = os.path.join(dir_name, mp3_file_name)

    # Load the video file
    video_clip = VideoFileClip(mp4_file_path)

    # Extract the audio from the video clip
    audio_clip = video_clip.audio

    # Write the audio clip as an MP3 file
    audio_clip.write_audiofile(mp3_file_path)

    # Close the clips to free up resources
    audio_clip.close()
    video_clip.close()
    return mp3_file_path


def split_audio_file(audio_file_path, chunk_length_ms=60000):
    from pydub import AudioSegment
    import math

    audio = AudioSegment.from_file(audio_file_path)
    total_length_ms = len(audio)
    num_chunks = math.ceil(total_length_ms / chunk_length_ms)
    chunk_files = []

    base_name = os.path.splitext(os.path.basename(audio_file_path))[0]
    dir_name = os.path.dirname(audio_file_path)

    for i in range(num_chunks):
        start_time = i * chunk_length_ms
        end_time = min((i + 1) * chunk_length_ms, total_length_ms)
        chunk = audio[start_time:end_time]
        chunk_file_name = f"{dir_name}/{base_name}_chunk_{i}.mp3"
        chunk.export(chunk_file_name, format="mp3")
        chunk_files.append(chunk_file_name)

    return chunk_files


def format_timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def transcribe_long_audio_file(audio_file_path, update_status_callback):
    import requests

    # Split the audio file into chunks
    chunk_files = split_audio_file(audio_file_path, chunk_length_ms=60000)

    transcripts = []
    total_chunks = len(chunk_files)
    for index, chunk_file in enumerate(chunk_files, start=1):
        # Update the status with chunk progress
        update_status_callback(f"Transcribing audio chunk {index} of {total_chunks}...")
        print(f"Transcribing {chunk_file}...")
        with open(chunk_file, "rb") as audio_file:
            response = requests.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {openai_api_key}"
                },
                files={
                    "file": (os.path.basename(chunk_file), audio_file, 'application/octet-stream')
                },
                data={
                    "model": "whisper-1",
                    "response_format": "verbose_json",
                    "language": "en"
                }
            )
            if response.status_code != 200:
                raise Exception(f"Request failed with status code {response.status_code}: {response.text}")
            transcript = response.json()
            transcripts.append(transcript)
        # Optionally delete the chunk file to save space
        os.remove(chunk_file)
        # Respect rate limits
        time.sleep(1)

    # Combine transcripts
    full_transcript = ""
    for transcript in transcripts:
        for segment in transcript['segments']:
            # Format timestamp
            start_time = format_timestamp(segment['start'])
            end_time = format_timestamp(segment['end'])
            text = segment['text'].strip()
            full_transcript += f"[{start_time} - {end_time}] {text}\n"

    return full_transcript


def save_transcript_to_file(title, url_or_path, transcript, file_name):
    with open(file_name, "w", encoding="utf-8") as text_file:
        text_file.write(title + "\n" + url_or_path + "\n")
        text_file.write("##############################\n")
        text_file.write(transcript)


def split_mp3(audio_file_path):
    # Placeholder function, implement as needed
    pass


class YouTubeDownloaderApp:
    def __init__(self, master):
        self.master = master
        master.title("YouTube Downloader and Transcriber")

        # Video URL or File selection
        self.url_label = tk.Label(master, text="Enter video URL:")
        self.url_label.grid(row=0, column=0, sticky=tk.W)

        self.url_entry = tk.Entry(master, width=50)
        self.url_entry.grid(row=0, column=1, columnspan=3, sticky=tk.W)

        self.or_label = tk.Label(master, text="or")
        self.or_label.grid(row=1, column=0)

        self.select_file_button = tk.Button(master, text="Select Video File", command=self.select_video_file)
        self.select_file_button.grid(row=1, column=1, sticky=tk.W)

        self.selected_file_label = tk.Label(master, text="No file selected")
        self.selected_file_label.grid(row=1, column=2, columnspan=2, sticky=tk.W)

        # Options
        self.save_video_var = tk.BooleanVar()
        self.transcribe_var = tk.BooleanVar()
        self.training_data_var = tk.BooleanVar()

        self.save_video_check = tk.Checkbutton(master, text="Save video file", variable=self.save_video_var)
        self.save_video_check.grid(row=2, column=0, sticky=tk.W)

        self.transcribe_check = tk.Checkbutton(master, text="Transcribe Audio", variable=self.transcribe_var,
                                               command=self.toggle_transcribe_options)
        self.transcribe_check.grid(row=2, column=1, sticky=tk.W)

        self.training_data_check = tk.Checkbutton(master, text="Use audio for training data",
                                                  variable=self.training_data_var)
        self.training_data_check.grid(row=2, column=2, sticky=tk.W)
        self.training_data_check.config(state='disabled')  # Disabled initially

        # Transcript file name
        self.transcript_label = tk.Label(master, text="Transcript file name (exclude .txt):")
        self.transcript_label.grid(row=3, column=0, sticky=tk.W)
        self.transcript_entry = tk.Entry(master, width=30)
        self.transcript_entry.grid(row=3, column=1, sticky=tk.W)
        self.transcript_label.config(state='disabled')
        self.transcript_entry.config(state='disabled')

        # Start button
        self.start_button = tk.Button(master, text="Start", command=self.start_process)
        self.start_button.grid(row=4, column=1)

        # Status label
        self.status_label = tk.Label(master, text="Ready")
        self.status_label.grid(row=5, column=0, columnspan=3, sticky=tk.W)

        # Variables to store selected file
        self.selected_video_file = None
        self.video_title = None

    def update_status(self, message):
        self.master.after(0, self.status_label.config, {'text': message})

    def select_video_file(self):
        file_path = filedialog.askopenfilename(initialdir="videos", title="Select Video File",
                                               filetypes=(("Video files", "*.mp4 *.webm"), ("All files", "*.*")))
        if file_path:
            self.selected_video_file = file_path
            self.selected_file_label.config(text=os.path.basename(file_path))
            self.url_entry.delete(0, tk.END)
        else:
            self.selected_video_file = None
            self.selected_file_label.config(text="No file selected")

    def toggle_transcribe_options(self):
        if self.transcribe_var.get():
            self.training_data_check.config(state='normal')
            self.transcript_label.config(state='normal')
            self.transcript_entry.config(state='normal')
        else:
            self.training_data_var.set(False)
            self.training_data_check.config(state='disabled')
            self.transcript_label.config(state='disabled')
            self.transcript_entry.config(state='disabled')

    def start_process(self):
        # Run the process in a separate thread to keep the GUI responsive
        threading.Thread(target=self.run_process).start()

    def run_process(self):
        video_url = self.url_entry.get().strip()
        save_video = self.save_video_var.get()
        transcribe = self.transcribe_var.get()
        training_data = self.training_data_var.get()
        transcript_file_name = self.transcript_entry.get().strip()

        if not video_url and not self.selected_video_file:
            self.master.after(0, messagebox.showerror, "Error", "Please enter a video URL or select a video file.")
            return

        # Proceed with downloading and processing
        if video_url:
            # Process from URL
            if save_video:
                self.update_status("Downloading video...")
                self.video_title, video_file_path = download_youtube_video(video_url)
                if video_file_path:
                    self.update_status(f"Video downloaded to: {video_file_path}")
                else:
                    self.master.after(0, messagebox.showerror, "Error", "Failed to download the video.")
                    self.update_status("Ready")
                    return
            else:
                # If not saving video, download audio directly
                self.update_status("Downloading audio...")
                _, audio_file_path = download_youtube_audio(video_url)
                if audio_file_path:
                    self.video_title = os.path.splitext(os.path.basename(audio_file_path))[0]
                    self.update_status(f"Audio downloaded to: {audio_file_path}")
                else:
                    self.master.after(0, messagebox.showerror, "Error", "Failed to download the audio.")
                    self.update_status("Ready")
                    return
        else:
            # Process from selected file
            video_file_path = self.selected_video_file
            self.video_title = os.path.splitext(os.path.basename(video_file_path))[0]
            self.update_status(f"Using selected video file: {video_file_path}")

        # Transcription
        if transcribe:
            if not transcript_file_name:
                self.master.after(0, messagebox.showerror, "Error", "Please enter a transcript file name.")
                self.update_status("Ready")
                return
            file_name = "text_content//" + transcript_file_name + ".txt"

            if not self.video_title:
                self.video_title = "Unknown Title"

            if video_url and not save_video:
                # Audio file path already obtained in the download_youtube_audio step
                pass
            elif not video_url:
                # Extract audio from video file
                self.update_status("Extracting audio from video...")
                audio_file_path = audio_from_mp4(video_file_path)
                self.update_status(f"Audio extracted to: {audio_file_path}")
            else:
                # We have the video file, extract audio
                self.update_status("Extracting audio from video...")
                audio_file_path = audio_from_mp4(video_file_path)
                self.update_status(f"Audio extracted to: {audio_file_path}")

            if audio_file_path:
                self.update_status("Transcribing audio...")
                try:
                    transcript = transcribe_long_audio_file(audio_file_path, self.update_status)
                except Exception as e:
                    self.master.after(0, messagebox.showerror, "Error", f"Transcription failed: {e}")
                    self.update_status("Ready")
                    return
                # Save transcript
                self.update_status("Saving transcript...")
                save_transcript_to_file(self.video_title, video_url if video_url else video_file_path, transcript,
                                        file_name)
                self.update_status(f"Transcript saved to: {file_name}")
                if training_data:
                    # Break up MP3 (Assuming split_mp3 function exists)
                    self.update_status("Splitting audio for training data...")
                    split_mp3(audio_file_path)
                    self.update_status("Audio split for training data.")
            else:
                self.master.after(0, messagebox.showerror, "Error", "Failed to get audio file.")
                self.update_status("Ready")
                return

        self.update_status("Process completed.")


if __name__ == "__main__":
    # Ensure required directories exist
    os.makedirs("videos", exist_ok=True)
    os.makedirs("audio", exist_ok=True)
    os.makedirs("text_content", exist_ok=True)

    root = tk.Tk()
    app = YouTubeDownloaderApp(root)
    root.mainloop()
