import os
import time
import logging
from watchdog.events import FileSystemEventHandler

class AudioFileHandler(FileSystemEventHandler):
    def __init__(self, pipeline, processing_lock=None):
        self.pipeline = pipeline
        self.processing_lock = processing_lock
        self.valid_extensions = ('.wav', '.mp3', '.aiff', '.flac')

    def on_created(self, event):
        if event.is_directory:
            return

        filename = event.src_path
        if "__PROCESSED" in os.path.splitext(os.path.basename(filename))[0]:
            return
        if not filename.lower().endswith(self.valid_extensions):
            logging.info(f"Ignored non-audio file: {filename}")
            return

        logging.info(f"New file detected: {filename}")
        
        if self.wait_for_file_stability(filename):
            logging.info(f"File stability confirmed: {filename}. Starting pipeline.")
            if self.processing_lock:
                with self.processing_lock:
                    self.pipeline.process_track(filename)
            else:
                self.pipeline.process_track(filename)
        else:
            logging.error(f"File stability check failed or timed out for: {filename}")

    def wait_for_file_stability(self, file_path, check_interval=2, stable_count_required=2):
        """
        Checks file size every `check_interval` seconds.
        Proceeds only when size remains constant for `stable_count_required` checks.
        """
        last_size = -1
        stable_count = 0
        
        # Safety timeout (e.g., 5 minutes max wait)
        max_retries = 150 
        
        for _ in range(max_retries):
            try:
                current_size = os.path.getsize(file_path)
            except FileNotFoundError:
                return False # File was moved or deleted during check

            if current_size == last_size and current_size > 0:
                stable_count += 1
            else:
                stable_count = 0 # Reset if size changed
            
            if stable_count >= stable_count_required:
                return True
            
            last_size = current_size
            time.sleep(check_interval)
            
        return False
