import time
import threading
import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import queue
from pynput import mouse, keyboard

# ------------------------------------------------------------------------------
# 데이터 모델 및 로직 (Model & Logic)
# ------------------------------------------------------------------------------

class MacroRecorder:
    def __init__(self, event_queue=None):
        self.events = []
        self.start_time = None
        self.is_recording = False
        self.mouse_listener = None
        self.keyboard_listener = None
        self.event_queue = event_queue
        self.ignore_keys = []

    def start(self):
        """녹화를 시작합니다."""
        self.events = []
        self.start_time = time.time()
        self.is_recording = True
        
        # 리스너 시작 (비동기)
        self.mouse_listener = mouse.Listener(
            on_move=self.on_move,
            on_click=self.on_click,
            on_scroll=self.on_scroll
        )
        self.keyboard_listener = keyboard.Listener(
            on_press=self.on_press,
            on_release=self.on_release
        )
        
        self.mouse_listener.start()
        self.keyboard_listener.start()

    def stop(self):
        """녹화를 중지합니다."""
        self.is_recording = False
        if self.mouse_listener:
            self.mouse_listener.stop()
        if self.keyboard_listener:
            self.keyboard_listener.stop()

    def _add_event(self, event_data, description):
        """이벤트를 리스트에 추가하고 UI 큐에 전송합니다."""
        self.events.append(event_data)
        if self.event_queue:
            self.event_queue.put(("record", description))

    def on_move(self, x, y):
        # 마우스 이동은 너무 빈번하게 발생하므로 UI 로그에는 남기지 않음 (성능 최적화)
        if self.is_recording:
            self.events.append({
                "type": "move",
                "time": time.time() - self.start_time,
                "x": x,
                "y": y
            })

    def on_click(self, x, y, button, pressed):
        if self.is_recording:
            action = "Pressed" if pressed else "Released"
            btn_str = str(button).replace("Button.", "")
            desc = f"Mouse {action}: {btn_str} at ({x}, {y})"
            
            event_data = {
                "type": "click",
                "time": time.time() - self.start_time,
                "x": x,
                "y": y,
                "button": str(button),
                "pressed": pressed,
                "desc": desc
            }
            self._add_event(event_data, desc)

    def on_scroll(self, x, y, dx, dy):
        if self.is_recording:
            desc = f"Scroll: {dy} at ({x}, {y})"
            event_data = {
                "type": "scroll",
                "time": time.time() - self.start_time,
                "x": x,
                "y": y,
                "dx": dx,
                "dy": dy,
                "desc": desc
            }
            self._add_event(event_data, desc)

    def on_press(self, key):
        if key == keyboard.Key.esc:
            # 기본 동작 무시
            pass

        # ignore_keys (단축키들)와 동일하면 무시
        if str(key) in self.ignore_keys:
            return

        if self.is_recording:
            try:
                key_char = key.char
                key_name = key.char
            except AttributeError:
                key_char = None
                key_name = str(key).replace("Key.", "")

            desc = f"Key Pressed: {key_name}"
            event_data = {
                "type": "press",
                "time": time.time() - self.start_time,
                "key": str(key),
                "key_char": key_char,
                "desc": desc
            }
            self._add_event(event_data, desc)

    def on_release(self, key):
        if self.is_recording:
            if str(key) in self.ignore_keys:
                return

            try:
                key_char = key.char
                key_name = key.char
            except AttributeError:
                key_char = None
                key_name = str(key).replace("Key.", "")

            desc = f"Key Released: {key_name}"
            event_data = {
                "type": "release",
                "time": time.time() - self.start_time,
                "key": str(key),
                "key_char": key_char,
                "desc": desc
            }
            self._add_event(event_data, desc)

class MacroPlayer:
    def __init__(self, event_queue=None):
        self.mouse_controller = mouse.Controller()
        self.keyboard_controller = keyboard.Controller()
        self.is_playing = False
        self.event_queue = event_queue

    def play(self, events, loop_count=1, speed=1.0, infinite=False):
        """녹화된 이벤트를 재생합니다."""
        if not events:
            return

        self.is_playing = True
        current_loop = 0
        
        while self.is_playing:
            # Check loop condition
            if not infinite:
                if current_loop >= loop_count:
                    break
            
            # Update UI status
            msg = f"Playing Loop {current_loop + 1}"
            if infinite:
                msg += " (∞)"
            
            if self.event_queue:
                self.event_queue.put(("status", msg))

            start_time = time.time()
            
            for i, event in enumerate(events):
                if not self.is_playing:
                    break

                target_time = event["time"] / speed
                current_time = time.time() - start_time
                
                if target_time > current_time:
                    time.sleep(target_time - current_time)

                self.execute_event(event)

                # UI 업데이트 (진행 상황 하이라이트) - 너무 잦은 업데이트 방지 (5개 중 1개만)
                if self.event_queue and "desc" in event and i & 7 == 0: 
                     self.event_queue.put(("highlight", i))

            current_loop += 1
            if self.is_playing:
                time.sleep(0.5) # 루프 간 짧은 대기

        self.is_playing = False
        if self.event_queue:
            self.event_queue.put(("finish", "Done"))

    def stop(self):
        self.is_playing = False

    def execute_event(self, event):
        etype = event["type"]
        
        try:
            if etype == "move":
                self.mouse_controller.position = (event["x"], event["y"])
                
            elif etype == "click":
                button = getattr(mouse.Button, event["button"].split('.')[-1], mouse.Button.left)
                if event["pressed"]:
                    self.mouse_controller.press(button)
                else:
                    self.mouse_controller.release(button)
                    
            elif etype == "scroll":
                self.mouse_controller.scroll(event["dx"], event["dy"])
                
            elif etype == "press" or etype == "release":
                key_str = event["key"]
                key = None
                if "Key." in key_str:
                    try:
                        key_attr = key_str.split('.')[-1]
                        key = getattr(keyboard.Key, key_attr)
                    except AttributeError:
                        pass
                else:
                    clean_key = key_str.replace("'", "")
                    if len(clean_key) == 1:
                        key = clean_key
                
                if key:
                    if etype == "press":
                        self.keyboard_controller.press(key)
                    else:
                        self.keyboard_controller.release(key)
        except Exception:
            # 재생 중 가끔 발생하는 예외 무시 (마우스 이동 오류 등)
            pass

# ------------------------------------------------------------------------------
# UI 레이어 (View & Controller)
# ------------------------------------------------------------------------------

class MacroApp:
    def __init__(self, root):
        self.root = root
        self.root.title("KM Macro v3.0") # 버전 변경
        self.root.geometry("850x700")
        try:
            self.root.iconbitmap("macro_icon.ico")
        except:
            pass
        
        # 스타일 설정 (모던한 느낌)
        self.style = ttk.Style()
        if "vista" in self.style.theme_names():
            self.style.theme_use("vista")
            
        # 커스텀 폰트 및 스타일
        self.style.configure("TButton", font=("Segoe UI", 10), padding=6)
        self.style.configure("Action.TButton", font=("Segoe UI", 12, "bold"), padding=12) # 아주 큰 버튼
        self.style.configure("Header.TLabel", font=("Segoe UI", 16, "bold"), foreground="#444")
        self.style.configure("Status.TLabel", font=("Segoe UI", 14, "bold"), foreground="#007acc")
        self.style.configure("TLabelframe.Label", font=("Segoe UI", 9, "bold"))
        self.style.configure("Small.TButton", font=("Segoe UI", 8)) # 설정용 작은 버튼
        
        self.queue = queue.Queue()
        self.recorder = MacroRecorder(self.queue)
        self.player = MacroPlayer(self.queue)
        
        # 전역 핫키 관련 변수 (레코드/플레이 분리)
        self.rec_hotkey_str = "Key.f9"     # 녹화 시작/중지
        self.play_hotkey_str = "Key.f10"   # 재생 시작/중지
        
        self.is_setting_hotkey = False
        self.hotkey_target = None
        self.global_listener = None
        
        # UI 생성
        self.create_menu()
        self.create_widgets()
        
        # Queue 모니터링 시작
        self.process_queue()
        
        # 전역 핫키 리스너 시작
        self.start_global_listener()

    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        
        file_menu.add_command(label="Load Macro...", command=self.load_macro)
        file_menu.add_command(label="Save Macro...", command=self.save_macro)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)

    def start_global_listener(self):
        """백그라운드에서 항상 동작하는 핫키 감지 리스너"""
        if self.global_listener:
            self.global_listener.stop()
            
        self.global_listener = keyboard.Listener(on_release=self.on_global_release)
        self.global_listener.start()

    def on_global_release(self, key):
        if self.is_setting_hotkey:
            return

        try:
            current_key_str = str(key)
            
            # 녹화 핫키
            if current_key_str == self.rec_hotkey_str:
                self.queue.put(("toggle_rec", None))
                
            # 재생 핫키
            elif current_key_str == self.play_hotkey_str:
                self.queue.put(("toggle_play", None))
                
        except Exception:
            pass

    def create_widgets(self):
        # 1. 상단 상태바 영역 (Header)
        header_frame = ttk.Frame(self.root, padding=20)
        header_frame.pack(fill="x", side="top")
        
        self.status_var = tk.StringVar(value="Ready")
        self.lbl_status = ttk.Label(header_frame, textvariable=self.status_var, style="Status.TLabel")
        self.lbl_status.pack(side="top", pady=5) # 상태를 가장 크게 중앙에

        # 2. 메인 컨텐츠 영역 (Paned Window)
        main_pane = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashrelief=tk.RAISED, bg="#e0e0e0")
        main_pane.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # --- 왼쪽 패널: Controls & Settings ---
        left_panel = ttk.Frame(main_pane, padding=10)
        main_pane.add(left_panel, minsize=320, width=350)

        # [Main Action Group] - Only Record and Play Buttons
        action_group = ttk.LabelFrame(left_panel, text=" Actions ", padding=15)
        action_group.pack(fill="x", pady=5)
        
        # Record Button
        self.btn_rec = ttk.Button(action_group, text="⚫ Record", command=self.toggle_record, style="Action.TButton")
        self.btn_rec.pack(fill="x", pady=5)
        
        # Play Button
        self.btn_play = ttk.Button(action_group, text="▶ Play", command=self.toggle_play, style="Action.TButton")
        self.btn_play.pack(fill="x", pady=5)

        ttk.Separator(left_panel, orient="horizontal").pack(fill="x", pady=15)

        # [Global Settings Group] - Hotkeys, Playback, System
        settings_frame = ttk.LabelFrame(left_panel, text=" Global Settings ", padding=15)
        settings_frame.pack(fill="x", pady=5)
        
        # 1. Hotkey Configuration
        hk_frame = ttk.Frame(settings_frame)
        hk_frame.pack(fill="x", pady=5)
        
        ttk.Label(hk_frame, text="Record Hotkey:", width=12).grid(row=0, column=0, sticky="w", pady=2)
        self.rec_hk_var = tk.StringVar(value="F9")
        ttk.Button(hk_frame, textvariable=self.rec_hk_var, command=lambda: self.open_hotkey_dialog('rec'), width=8).grid(row=0, column=1, sticky="w", pady=2)
        
        ttk.Label(hk_frame, text="Play Hotkey:", width=12).grid(row=1, column=0, sticky="w", pady=2)
        self.play_hk_var = tk.StringVar(value="F10")
        ttk.Button(hk_frame, textvariable=self.play_hk_var, command=lambda: self.open_hotkey_dialog('play'), width=8).grid(row=1, column=1, sticky="w", pady=2)
        
        ttk.Separator(settings_frame, orient="horizontal").pack(fill="x", pady=10)

        # 2. Playback Settings
        pb_frame = ttk.Frame(settings_frame)
        pb_frame.pack(fill="x", pady=5)
        
        ttk.Label(pb_frame, text="Loop(s):").grid(row=0, column=0, sticky="w", pady=2)
        self.loop_var = tk.IntVar(value=1)
        self.loop_entry = ttk.Entry(pb_frame, textvariable=self.loop_var, width=5)
        self.loop_entry.grid(row=0, column=1, sticky="w", padx=5, pady=2)
        
        self.infinite_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(pb_frame, text="∞ Infinite", variable=self.infinite_var, command=self.toggle_infinite_ui).grid(row=0, column=2, sticky="w", padx=5, pady=2)
        
        ttk.Label(pb_frame, text="Speed (x):").grid(row=1, column=0, sticky="w", pady=2)
        self.speed_var = tk.DoubleVar(value=1.0)
        ttk.Entry(pb_frame, textvariable=self.speed_var, width=5).grid(row=1, column=1, sticky="w", padx=5, pady=2)
        
        ttk.Separator(settings_frame, orient="horizontal").pack(fill="x", pady=10)
        
        # 3. System Settings
        self.topmost_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(settings_frame, text="Always on Top", variable=self.topmost_var, command=self.toggle_topmost).pack(anchor="w", pady=2)

        # [Bottom Actions]
        bottom_frame = ttk.Frame(left_panel)
        bottom_frame.pack(side="bottom", fill="x", pady=10)
        
        # File Action Buttons (Restore)
        file_btn_frame = ttk.Frame(bottom_frame)
        file_btn_frame.pack(fill="x", pady=(0, 5))
        
        ttk.Button(file_btn_frame, text="Save", command=self.save_macro).pack(side="left", fill="x", expand=True, padx=(0, 2))
        ttk.Button(file_btn_frame, text="Load", command=self.load_macro).pack(side="left", fill="x", expand=True, padx=(2, 0))
        
        ttk.Button(bottom_frame, text="Clear List", command=self.clear_list).pack(fill="x")


        # --- 오른쪽 패널: Event Log ---
        right_panel = ttk.Frame(main_pane, padding=10)
        main_pane.add(right_panel, width=450)
        
        log_header = ttk.Frame(right_panel)
        log_header.pack(fill="x", pady=(0, 5))
        ttk.Label(log_header, text="Event Log", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.lbl_count = ttk.Label(log_header, text="(0 events)", font=("Segoe UI", 9))
        self.lbl_count.pack(side="right")
        
        # Listbox with Scrollbar
        list_container = ttk.Frame(right_panel)
        list_container.pack(fill="both", expand=True)
        
        self.scrollbar = ttk.Scrollbar(list_container)
        self.event_list = tk.Listbox(list_container, 
                                     yscrollcommand=self.scrollbar.set, 
                                     font=("Consolas", 10), 
                                     activestyle="none",
                                     selectbackground="#007acc",
                                     selectforeground="white",
                                     borderwidth=1,
                                     relief="solid")
        self.scrollbar.config(command=self.event_list.yview)
        
        self.event_list.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        # 하단 상태바 (간단 정보)
        self.info_bar = ttk.Label(self.root, text=" Ready.", relief="sunken", anchor="w", font=("Segoe UI", 9))
        self.info_bar.pack(side="bottom", fill="x")

        # 초기 설정 적용
        self.update_ui_state()
        self.toggle_infinite_ui()


    # --------------------------------------------------------------------------
    # Logic Methods
    # --------------------------------------------------------------------------
    def update_ui_state(self):
        """버튼 텍스트 및 라벨 업데이트"""
        rec_display = self.rec_hk_var.get()
        play_display = self.play_hk_var.get()

        if self.recorder.is_recording:
            # 녹화 중: Record 버튼은 정지 버튼으로, Play 버튼은 비활성화
            self.btn_rec.config(text=f"⏹ STOP RECORDING ({rec_display})", state="normal")
            self.btn_play.config(state="disabled")
        else:
            # 대기 중
            self.btn_rec.config(text=f"⚫ RECORD ({rec_display})", state="normal")
            
            if self.player.is_playing:
                # 재생 중: Play 버튼 비활성화 (버그 방지 및 사용자 요청), Record 버튼 비활성화
                self.btn_play.config(text=f"Running... (Press {play_display} to Stop)", state="disabled")
                self.btn_rec.config(state="disabled")
            else:
                # 완전 대기 상태
                self.btn_play.config(text=f"▶ PLAY ({play_display})", state="normal")
                self.btn_rec.config(state="normal")
    
    def toggle_infinite_ui(self):
        if self.infinite_var.get():
            self.loop_entry.config(state="disabled")
        else:
            self.loop_entry.config(state="normal")
            
    def toggle_topmost(self):
        self.root.attributes("-topmost", self.topmost_var.get())

    def open_hotkey_dialog(self, target):
        self.is_setting_hotkey = True
        self.hotkey_target = target
        
        title = "Set Record Hotkey" if target == 'rec' else "Set Play Hotkey"
        
        self.hotkey_popup = tk.Toplevel(self.root)
        self.hotkey_popup.title(title)
        self.hotkey_popup.geometry("300x150")
        
        self.hotkey_popup.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 150
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 75
        self.hotkey_popup.geometry(f"+{x}+{y}")
        self.hotkey_popup.attributes("-topmost", True)
        
        tk.Label(self.hotkey_popup, text=f"Press any key for {title}...", font=("Segoe UI", 11)).pack(pady=40)
        
        self.popup_listener = keyboard.Listener(on_release=self.on_popup_key)
        self.popup_listener.start()
        self.hotkey_popup.protocol("WM_DELETE_WINDOW", self.close_hotkey_dialog)

    def on_popup_key(self, key):
        if not self.is_setting_hotkey: return
        
        if self.hotkey_target == 'rec':
            self.rec_hotkey_str = str(key)
        elif self.hotkey_target == 'play':
            self.play_hotkey_str = str(key)
            
        self.root.after(0, self.update_ui_state)
        self.root.after(0, self.close_hotkey_dialog)

    def close_hotkey_dialog(self):
        self.is_setting_hotkey = False
        self.hotkey_target = None
        if hasattr(self, 'popup_listener') and self.popup_listener:
            self.popup_listener.stop()
        if hasattr(self, 'hotkey_popup') and self.hotkey_popup:
            self.hotkey_popup.destroy()

    def process_queue(self):
        try:
            while True:
                msg_type, data = self.queue.get_nowait()
                
                if msg_type == "record":
                    idx = len(self.recorder.events)
                    self.event_list.insert(tk.END, f"{idx}. {data}")
                    self.event_list.see(tk.END)
                    self.lbl_count.config(text=f"({idx} events)")
                
                elif msg_type == "status":
                    self.status_var.set(data)
                    self.lbl_status.configure(foreground="#007acc")
                
                elif msg_type == "toggle_rec":
                    self.toggle_record()
                    
                elif msg_type == "toggle_play":
                    self.toggle_play()

                elif msg_type == "finish":
                    self.status_var.set("Ready")
                    self.lbl_status.configure(foreground="#333")
                    self.info_bar.config(text=" Playback finished.")
                    self.update_ui_state() # Reset button states
                
                elif msg_type == "highlight":
                    try: 
                        self.event_list.selection_clear(0, tk.END)
                        self.event_list.selection_set(data)
                        self.event_list.see(data)
                    except: pass

        except queue.Empty:
            pass
        finally:
            self.root.after(50, self.process_queue)

    def toggle_record(self):
        if self.recorder.is_recording:
            # STOP RECORDING
            self.recorder.stop()
            self.status_var.set("Ready")
            self.lbl_status.configure(foreground="#333")
            self.info_bar.config(text=f" Finished. {len(self.recorder.events)} events.")
        else:
            # START RECORDING
            # 재생중이면 무시 혹은 정지? -> 정지 후 시작이 안전하나, 일단 재생중이면 시작 불가 (UI disabled)
            if self.player.is_playing:
                return # Prevent recording while playing

            self.clear_list()
            self.recorder.ignore_keys = [self.rec_hotkey_str, self.play_hotkey_str]
            
            self.status_var.set("Recording...")
            self.lbl_status.configure(foreground="red")
            self.info_bar.config(text=" Recording started...")
            self.recorder.start()
            
        self.update_ui_state()

    def toggle_play(self):
        if self.player.is_playing:
            # STOP PLAYBACK
            self.player.stop()
            self.status_var.set("Stopped")
            self.lbl_status.configure(foreground="red")
        else:
            # START PLAYBACK
            if self.recorder.is_recording:
                return # Prevent playing while recording
                
            if not self.recorder.events:
                messagebox.showwarning("Warning", "No macro recorded!")
                return
                
            self.status_var.set("Playing...")
            self.lbl_status.configure(foreground="green")
            
            loop_count = self.loop_var.get()
            speed = self.speed_var.get()
            is_infinite = self.infinite_var.get()
            
            threading.Thread(target=self.player.play, args=(self.recorder.events, loop_count, speed, is_infinite), daemon=True).start()
            
        self.update_ui_state()

    def clear_list(self):
        self.event_list.delete(0, tk.END)
        self.recorder.events = []
        self.lbl_count.config(text="(0 events)")
        self.info_bar.config(text=" List cleared.")

    def save_macro(self):
        if not self.recorder.events:
            messagebox.showwarning("Warning", "No events to save!")
            return
        filename = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON Files", "*.json")])
        if filename:
            with open(filename, 'w') as f:
                json.dump(self.recorder.events, f)
            messagebox.showinfo("Success", "Saved successfully!")
            self.info_bar.config(text=f" Saved to {filename}")

    def load_macro(self):
        filename = filedialog.askopenfilename(filetypes=[("JSON Files", "*.json")])
        if filename:
            with open(filename, 'r') as f:
                self.recorder.events = json.load(f)
            
            self.clear_list()
            for i, event in enumerate(self.recorder.events):
                desc = event.get("desc", f"Event {i}")
                self.event_list.insert(tk.END, f"{i+1}. {desc}")
            
            self.lbl_count.config(text=f"({len(self.recorder.events)} events)")
            self.info_bar.config(text=f" Loaded from {filename}")

if __name__ == "__main__":
    try:
        # Windows 태스크바 아이콘 문제 해결을 위한 AppID 설정
        import ctypes
        myappid = 'robotsw.macro.app.v3' # 임의의 고유 ID
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except:
        pass

    try:
        root = tk.Tk()
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except:
            pass
            
        app = MacroApp(root)
        root.mainloop()
    except Exception as e:
        print(f"Error: {e}")
