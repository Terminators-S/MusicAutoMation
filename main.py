import os
import time
import logging
from watchdog.observers import Observer
from watcher import AudioFileHandler
from audio_pipeline import AudioPipeline

# --- Configuration ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIRS = {
    "input": os.path.join(BASE_DIR, "1_Raw_Input"),
    "stems": os.path.join(BASE_DIR, "2_Processing_Stems"),
    "mixed": os.path.join(BASE_DIR, "3_Mixed_Unmastered"),
    "output": os.path.join(BASE_DIR, "4_DistroKid_Ready"),
    "lyrics": os.path.join(BASE_DIR, "5_Lyrics_Subtitles"),
    "stems_archive": os.path.join(BASE_DIR, "6_Stem_Archive"),
    "logs": os.path.join(BASE_DIR, "Logs"),
    "errors": os.path.join(BASE_DIR, "1_Raw_Input", "_ERROR") # For failed files
}

def setup_directories():
    """Ensures all required directories exist."""
    for key, path in DIRS.items():
        if not os.path.exists(path):
            os.makedirs(path)
            print(f"Created directory: {path}")

def setup_logging():
    """Configures logging to both file and console."""
    log_file = os.path.join(DIRS["logs"], "automaster.log")
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    logging.info("AutoMaster Pro Started. Logging initialized.")

def main():
    # 1. Setup Environment
    setup_directories()
    setup_logging()

    # 2. Initialize Pipeline Logic
    pipeline = AudioPipeline(DIRS)

    # 3. Initialize Watcher
    event_handler = AudioFileHandler(pipeline)
    observer = Observer()
    observer.schedule(event_handler, DIRS["input"], recursive=False)
    
    logging.info(f"Watching directory: {DIRS['input']}")
    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logging.info("Stopping AutoMaster Pro...")
        observer.stop()
    
    observer.join()

if __name__ == "__main__":
    main()