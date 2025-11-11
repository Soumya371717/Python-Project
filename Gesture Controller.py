import cv2
import mediapipe as mp
import pyautogui
import time
import os
import subprocess
import pathlib
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox, font as tkfont
import platform
import json
import datetime

# --------- Constants & Globals ----------
COMMAND_COOLDOWN = 2.0
RECENT_FILES_PATH = "recent_files.json"
GESTURE_LOG_PATH = "gesture_log.txt"

demo_mode = False
high_contrast = False
menu_mode = False
help_mode = False
menu_selection = 0
PRESENTATION_FILE_PATH = None

options_menu = [
    "Toggle High Contrast",
    "Toggle Demo Mode",
    "Show Gesture Guide",
    "Open New File",
    "Quit"
]

# ---- Utility Functions ----

def search_for_file(filename):
    dirs = [
        os.getcwd(),
        os.path.join(os.path.expanduser('~'), 'Desktop'),
        os.path.join(os.path.expanduser('~'), 'Documents'),
        os.path.join(os.path.expanduser('~'), 'Downloads')
    ]
    for d in dirs:
        candidate = os.path.join(d, filename)
        if os.path.exists(candidate):
            return candidate
    return None

def load_recent_files():
    try:
        with open(RECENT_FILES_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return []

def save_recent_file(path):
    recents = load_recent_files()
    if path in recents: recents.remove(path)
    recents.insert(0, path)
    if len(recents) > 7: recents = recents[:7]
    with open(RECENT_FILES_PATH, 'w') as f: json.dump(recents, f)

def log_gesture(gesture_name):
    try:
        with open(GESTURE_LOG_PATH, "a") as f:
            f.write(f"{datetime.datetime.now()} - {gesture_name}\n")
    except Exception: pass

def launch_presentation(file_path):
    try:
        path_str = str(pathlib.Path(file_path).resolve())
        if platform.system() == "Windows":
            os.startfile(path_str)
        elif platform.system() == "Darwin":
            subprocess.Popen(['open', path_str])
        else:
            subprocess.Popen(['xdg-open', path_str])
        time.sleep(3); pyautogui.click(x=100, y=100)
        return True
    except Exception: return False

def finger_is_up(landmarks, tip_index, pip_index):
    if tip_index == 4:
        return landmarks[tip_index].x < landmarks[1].x - 0.05 or landmarks[tip_index].x > landmarks[1].x + 0.05
    else:
        return landmarks[tip_index].y < landmarks[pip_index].y

# ---------- HUD Class (Big Text, No Images) -------------
class HUDWindow:
    def _init_(self):
        self.root = tk.Tk()
        self.root.title("Presentation HUD")
        self.root.attributes("-topmost",True)
        self.root.geometry("+100+100")
        self.message_label = tk.Label(self.root, text="", fg="white", bg="black", font=("Arial", 32, "bold"), anchor="center", justify="center", wraplength=800)
        self.message_label.pack(expand=True, fill="both")
        self.root.configure(bg="black")

    def update(self, msg):
        self.message_label.config(text=msg)
        self.root.update()

    def hide(self):
        self.root.withdraw()
    def show(self):
        self.root.deiconify()

# ---------- Gesture Recognition -----------
def get_gesture_types(fingers_up):
    thumb, index, middle, ring, pinky = fingers_up
    if thumb and not index and not middle and not ring and not pinky:
        return "thumb_only"
    if sum(fingers_up) == 5:
        return "five_fingers"
    if sum(fingers_up) == 1 and index:
        return "one_finger"
    if sum(fingers_up) == 2 and index and middle and not ring and not pinky and not thumb:
        return "two_fingers"
    if sum(fingers_up) == 3 and index and middle and ring:
        return "three_fingers"
    if not any(fingers_up):
        return "closed_fist"
    return None

def prompt_file_name_or_dialog():
    try:
        root = tk.Tk()
        root.withdraw()
        choice = messagebox.askquestion("File selection","Select file using dialog?\n\nYes: Dialog\nNo: Enter file name (filename.ext)")
        if choice == "yes":
            path = filedialog.askopenfilename(title="Select your presentation file")
        else:
            recents = load_recent_files()
            msg = "Enter file name (e.g., mySlides.pptx):\n\nRecent:\n" + "\n".join(recents[:5])
            path = simpledialog.askstring("File name", msg)
        root.destroy()
        return path
    except Exception as e:
        print("Error in file dialog:", e)
        return None

def select_new_presentation():
    global PRESENTATION_FILE_PATH
    while True:
        PRESENTATION_FILE_PATH = prompt_file_name_or_dialog()
        if PRESENTATION_FILE_PATH is None or PRESENTATION_FILE_PATH == "":
            print("No file selected. Try again or quit (close window).")
            continue
        if not os.path.isabs(PRESENTATION_FILE_PATH):
            searched_path = search_for_file(PRESENTATION_FILE_PATH)
            if searched_path:
                PRESENTATION_FILE_PATH = searched_path
            else:
                print("File not found.")
                time.sleep(2)
                continue
        if not launch_presentation(PRESENTATION_FILE_PATH):
            print("File could not be opened.")
            time.sleep(2)
            continue
        save_recent_file(PRESENTATION_FILE_PATH)
        return True

def get_hand_size(lm_list, img_shape):
    x1 = int(lm_list[5].x * img_shape[1])
    y1 = int(lm_list[5].y * img_shape[0])
    x2 = int(lm_list[17].x * img_shape[1])
    y2 = int(lm_list[17].y * img_shape[0])
    return ((x1-x2)**2 + (y1-y2)**2)*0.5

# ----- Demo/Guide Overlay (Big Text) --------
def gesture_guide_message():
    return (
        "GESTURE GUIDE\n\n"
        "One Finger Up:    Next Slide / Move forward in menu\n"
        "Two Fingers Up:   Previous Slide / Move back in menu\n"
        "Thumb Only Up:    ESC (Exit slideshow) / SELECT option (in menu)\n"
        "Five Fingers Up:  F5 (Start/Restart slideshow)\n"
        "Three Fingers Up: Open Menu OR Help/Guide overlay\n"
        "Closed Fist:      Pause (main) / Exit Menu or Help\n"
        "\nMenu: Navigate w/ 1/2 Finger. SELECT w/ Thumb Only Up!"
        "\n# TODO: Add icons/images for visual help here, if needed!"
    )

# ------------ MAIN -----------------------------

print("\nPresentation Controller: Updated Gestures & Cooldown ALWAYS Visible\n")
print("Main Gestures: 1=Next, 2=Prev, Thumb=ESC, 5=F5, Fist=Pause, 3 fingers open menu/help\n")

present_loaded = select_new_presentation()
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("Error: No webcam detected."); input("Press enter to exit."); exit()
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
hands = mp.solutions.hands.Hands(
    static_image_mode=False,max_num_hands=2,
    min_detection_confidence=0.7,min_tracking_confidence=0.5)
hud = HUDWindow(); hud.show()
frame_skip = 1; frame_idx = 0; exit_program = False
last_command_time = time.time()

while cap.isOpened() and not exit_program:
    success, image = cap.read(); frame_idx += 1
    if not success or (frame_idx % frame_skip != 0): continue
    image = cv2.flip(image, 1)
    image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    results = hands.process(image_rgb)
    hand_message = ""
    cooldown_left = max(0, COMMAND_COOLDOWN - (time.time() - last_command_time))
    gesture_detected = None

    if results.multi_hand_landmarks:
        for hand_landmarks in results.multi_hand_landmarks:
            lm_list = hand_landmarks.landmark
            thumb = finger_is_up(lm_list, 4, 2)
            index = finger_is_up(lm_list, 8, 6)
            middle = finger_is_up(lm_list, 12, 10)
            ring = finger_is_up(lm_list, 16, 14)
            pinky = finger_is_up(lm_list, 20, 18)
            fingers_up = [thumb, index, middle, ring, pinky]
            gesture = get_gesture_types(fingers_up)
            hand_size = get_hand_size(lm_list, image.shape)
            if hand_size < 60:
                hand_message = "Move hand closer to camera"
            elif hand_size > 200:
                hand_message = "Move hand farther from camera"
            else:
                hand_message = ""

            # MENU - GESTURE NAVIGATION (Big Text ONLY)
            if menu_mode:
                msg = "MENU\n"
                for i, opt in enumerate(options_menu):
                    sel = ">>  " if i == menu_selection else "    "
                    msg += f"{sel}{opt}\n"
                msg += "\nNEXT: 1 Finger  PREV: 2 Fingers  SELECT: Thumb Only  EXIT: Fist  HELP: 3 Fingers"
                msg += f"\nCooldown: {cooldown_left:.1f} sec" if cooldown_left > 0 else ""
                hud.update(msg)
                if gesture == "one_finger":
                    menu_selection = (menu_selection + 1) % len(options_menu)
                elif gesture == "two_fingers":
                    menu_selection = (menu_selection - 1) % len(options_menu)
                elif gesture == "thumb_only":
                    chosen = options_menu[menu_selection]
                    if chosen == "Toggle High Contrast":
                        high_contrast = not high_contrast; hud.update("High Contrast Toggled")
                    elif chosen == "Toggle Demo Mode":
                        demo_mode = not demo_mode; hud.update("Demo Mode Toggled")
                    elif chosen == "Show Gesture Guide":
                        help_mode = True
                    elif chosen == "Open New File":
                        present_loaded = select_new_presentation(); hud.update("New File Opened")
                    elif chosen == "Quit":
                        exit_program = True; hud.update("Quitting..."); break
                    menu_mode = False; time.sleep(1.2)
                elif gesture == "three_fingers":
                    help_mode = True
                    time.sleep(1.2)
                elif gesture == "closed_fist":
                    menu_mode = False; hud.update("")
                break
            # GESTURE GUIDE helpers
            elif help_mode:
                msg = gesture_guide_message()
                msg += f"\nCooldown: {cooldown_left:.1f} sec" if cooldown_left > 0 else ""
                hud.update(msg)
                if gesture == "closed_fist":
                    help_mode = False; hud.update("")
                break
            # NORMAL - GESTURE CONTROL
            else:
                if gesture == "five_fingers" and cooldown_left <= 0 and hand_message == "":
                    pyautogui.press("f5"); hud.update("Started/Restarted Slideshow (F5)")
                    last_command_time = time.time()
                    time.sleep(1)
                elif gesture == "thumb_only" and cooldown_left <= 0 and hand_message == "":
                    pyautogui.press("esc"); hud.update("Exited Slideshow (ESC)")
                    last_command_time = time.time()
                    time.sleep(1)
                elif gesture == "one_finger" and cooldown_left <= 0 and hand_message == "":
                    pyautogui.press("right"); hud.update("Next Slide!")
                    last_command_time = time.time()
                    time.sleep(0.8)
                elif gesture == "two_fingers" and cooldown_left <= 0 and hand_message == "":
                    pyautogui.press("left"); hud.update("Previous Slide!")
                    last_command_time = time.time()
                    time.sleep(0.8)
                elif gesture == "closed_fist":
                    hud.update("Paused (Fist)")
                elif gesture == "three_fingers":
                    menu_mode = True; menu_selection = 0; break
                log_gesture(gesture)

    # HUD feedback always visible: Show big advice/cooldown
    status_text = (hand_message if hand_message else "")
    status_text += f"\nCooldown: {cooldown_left:.1f} sec"
    if not (menu_mode or help_mode):
        hud.update(status_text if status_text else "")

cap.release()
cv2.destroyAllWindows()
hud.root.destroy()
print("Session ended.")