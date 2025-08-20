import pytesseract
from PIL import ImageGrab, Image, ImageEnhance, ImageFilter
import time
from datetime import datetime
import os
import re
import threading
import tkinter as tk
import pyautogui
import numpy as np

class BackgroundTextExtractor:
    def __init__(self):
        # Tesseract 경로 설정
        pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        
        # 설치된 언어 확인
        try:
            self.available_languages = pytesseract.get_languages()
            print(f"사용 가능한 언어: {self.available_languages}")
        except Exception as e:
            print(f"언어 확인 오류: {e}")
            self.available_languages = ['eng']
        
        # 한글+영어만 사용 (일본어, 중국어 제거)
        priority_langs = ['kor', 'eng']  # 언어 단순화
        self.active_languages = [lang for lang in priority_langs if lang in self.available_languages]
        self.lang_string = '+'.join(self.active_languages)
        
        print(f"활성화된 언어: {self.active_languages}")
        
        self.previous_texts = set()
        self.running = False
        self.extracted_count = 0
        self.current_task = None
        
    def capture_screen(self, region=None):
        """화면 캡처"""
        try:
            screenshot = ImageGrab.grab(bbox=region)
            return screenshot
        except Exception as e:
            print(f"화면 캡처 오류: {e}")
            return None
    
    def enhance_image(self, image):
        """강화된 이미지 전처리"""
        try:
            if image is None:
                return None
            
            # 1. 크기 확대 (더 크게)
            width, height = image.size
            if width > 0 and height > 0:
                scale_factor = max(3, min(5, 1200 // max(width, height)))  # 더 크게 확대
                new_size = (width * scale_factor, height * scale_factor)
                image = image.resize(new_size, Image.Resampling.LANCZOS)
            
            # 2. 그레이스케일 변환
            if image.mode != 'L':
                image = image.convert('L')
            
            # 3. 노이즈 제거 (PIL 기본 필터 사용)
            image = image.filter(ImageFilter.MedianFilter(size=3))
            
            # 4. 대비 향상 (더 강하게)
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(2.0)  # 1.5 → 2.0
            
            # 5. 선명도 향상 (더 강하게)
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(2.0)  # 1.2 → 2.0
            
            # 6. 이진화 (흑백으로 명확하게)
            import numpy as np
            img_array = np.array(image)
            
            # Otsu's 방법으로 최적 임계값 자동 계산
            threshold = self.otsu_threshold(img_array)
            binary_array = np.where(img_array > threshold, 255, 0).astype(np.uint8)
            
            image = Image.fromarray(binary_array)
            
            return image
            
        except Exception as e:
            print(f"이미지 향상 오류: {e}")
            return image
    
    def otsu_threshold(self, img_array):
        """Otsu 알고리즘으로 최적 임계값 계산"""
        try:
            # 히스토그램 계산
            hist = np.histogram(img_array, bins=256, range=(0, 256))[0]
            hist = hist.astype(float)
            
            # 전체 픽셀 수
            total_pixels = img_array.size
            
            # 최적 임계값 찾기
            current_max = 0
            threshold = 0
            
            sum_total = np.sum(np.arange(256) * hist)
            sum_background = 0
            weight_background = 0
            
            for i in range(256):
                weight_background += hist[i]
                if weight_background == 0:
                    continue
                    
                weight_foreground = total_pixels - weight_background
                if weight_foreground == 0:
                    break
                    
                sum_background += i * hist[i]
                
                mean_background = sum_background / weight_background
                mean_foreground = (sum_total - sum_background) / weight_foreground
                
                # 클래스 간 분산 계산
                variance_between = weight_background * weight_foreground * \
                                 (mean_background - mean_foreground) ** 2
                
                if variance_between > current_max:
                    current_max = variance_between
                    threshold = i
                    
            return threshold
        except:
            return 128  # 기본값
    
    def extract_text(self, image):
        """향상된 텍스트 추출"""
        if image is None:
            return ""
            
        try:
            # 이미지 향상
            enhanced = self.enhance_image(image)
            
            if enhanced is None:
                return ""
            
            # 여러 OCR 설정으로 시도
            configs = [
                '--oem 3 --psm 6',  # 기본 설정
                '--oem 3 --psm 8',  # 단일 단어
                '--oem 3 --psm 7',  # 단일 텍스트 라인
                '--oem 3 --psm 13'  # Raw line. Treat as a single text line
            ]
            
            best_text = ""
            best_confidence = 0
            
            for config in configs:
                try:
                    # OCR 실행
                    text = pytesseract.image_to_string(enhanced, lang=self.lang_string, config=config)
                    cleaned = self.clean_text(text)
                    
                    if cleaned and len(cleaned) > len(best_text):
                        # 신뢰도 체크 (한글/영어 비율)
                        confidence = self.calculate_confidence(cleaned)
                        if confidence > best_confidence:
                            best_text = cleaned
                            best_confidence = confidence
                            
                except Exception as e:
                    continue
            
            return best_text if best_confidence > 0.3 else ""  # 신뢰도 30% 이상만 반환
            
        except Exception as e:
            print(f"OCR 오류: {e}")
            return ""
    
    def calculate_confidence(self, text):
        """텍스트 신뢰도 계산"""
        if not text:
            return 0
        
        # 한글, 영어, 숫자, 기본 특수문자 비율 계산
        valid_chars = len(re.findall(r'[가-힣a-zA-Z0-9\s\.\,\!\?\-\(\)]', text))
        total_chars = len(text)
        
        if total_chars == 0:
            return 0
        
        confidence = valid_chars / total_chars
        
        # 너무 짧으면 신뢰도 낮춤
        if len(text) < 3:
            confidence *= 0.5
        
        # 반복되는 패턴 체크 (같은 문자 반복)
        if len(set(text.replace(' ', ''))) < len(text) * 0.3:
            confidence *= 0.5
            
        return confidence
    
    def clean_text(self, text):
        """강화된 텍스트 정리"""
        if not text:
            return ""
        
        # 1. 기본 정리
        cleaned = text.strip()
        
        # 2. 특수문자 정리 (일부 허용)
        # 한글, 영어, 숫자, 기본 특수문자만 허용
        cleaned = re.sub(r'[^\w가-힣\s\.\,\!\?\-\(\)\:\;]', ' ', cleaned)
        
        # 3. 공백 정리
        cleaned = ' '.join(cleaned.split())
        
        # 4. 너무 짧으면 제거
        if len(cleaned) < 2:
            return ""
        
        # 5. 의미있는 문자 비율 확인 (더 엄격하게)
        meaningful_chars = len(re.findall(r'[가-힣a-zA-Z0-9]', cleaned))
        if len(cleaned) > 0 and meaningful_chars / len(cleaned) < 0.5:  # 50% 이상이어야 함
            return ""
        
        # 6. 반복 패턴 제거 (같은 문자 3번 이상 반복)
        cleaned = re.sub(r'(.)\1{2,}', r'\1', cleaned)
        
        # 7. 단일 문자 반복 제거
        if len(set(cleaned.replace(' ', ''))) < 3 and len(cleaned) > 5:
            return ""
            
        return cleaned
    
    def is_duplicate(self, text):
        """중복 확인"""
        text_hash = hash(text.lower().replace(' ', ''))
        if text_hash in self.previous_texts:
            return True
        
        if len(self.previous_texts) > 20:
            self.previous_texts.clear()
        
        self.previous_texts.add(text_hash)
        return False
    
    def save_text(self, text, filename=None):
        """텍스트 저장"""
        if not text or self.is_duplicate(text):
            return False
            
        if filename is None:
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            filename = os.path.join(desktop, "background_extracted_texts.txt")
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            with open(filename, 'a', encoding='utf-8') as f:
                f.write(f"\n[{timestamp}] 추출 #{self.extracted_count + 1}\n")
                f.write(f"작업: {self.current_task}\n")
                f.write(f"내용: {text}\n")
                f.write("-" * 60 + "\n")
            
            self.extracted_count += 1
            print(f"✅ [{self.extracted_count}] 저장: {text[:30]}{'...' if len(text) > 30 else ''}")
            return True
            
        except Exception as e:
            print(f"저장 오류: {e}")
            return False
    
    def monitor_fullscreen(self):
        """1번: 백그라운드 전체 화면 텍스트 저장"""
        self.current_task = "1번: 백그라운드 전체 텍스트 저장"
        self.running = True
        
        print(f"🔴 {self.current_task} 시작!")
        
        while self.running:
            try:
                screen = self.capture_screen()
                
                if screen:
                    text = self.extract_text(screen)
                    if text and len(text) >= 5:
                        self.save_text(text)
                
                time.sleep(3)  # 3초 간격
                
            except Exception as e:
                print(f"❌ 모니터링 오류: {e}")
                time.sleep(3)
        
        print(f"🟢 {self.current_task} 종료 - 총 {self.extracted_count}개 추출")
    
    def monitor_region(self, region):
        """2번: 창 선택 영역 텍스트 저장"""
        self.current_task = f"2번: 창 선택 영역 텍스트 저장 {region}"
        self.running = True
        
        print(f"🔴 {self.current_task} 시작!")
        
        while self.running:
            try:
                screen = self.capture_screen(region)
                
                if screen:
                    text = self.extract_text(screen)
                    if text and len(text) >= 5:
                        self.save_text(text)
                
                time.sleep(2)  # 2초 간격
                
            except Exception as e:
                print(f"❌ 모니터링 오류: {e}")
                time.sleep(2)
        
        print(f"🟢 {self.current_task} 종료 - 총 {self.extracted_count}개 추출")
    
    def stop_monitoring(self):
        """모니터링 중지"""
        self.running = False
        self.current_task = None

class MouseFollowingMenu:
    def __init__(self, extractor):
        self.extractor = extractor
        self.root = None
        self.menu_visible = True
        self.background_thread = None
        self.dragging = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.hide_timer = None
        self.mouse_tracker = None  # 마우스 추적 스레드 추가
        self.last_mouse_pos = (0, 0)
        self.create_menu()
        
    def create_menu(self):
        """드래그 가능한 메뉴 생성"""
        self.root = tk.Tk()
        self.root.title("백그라운드 텍스트 추출기")
        self.root.geometry("180x180+100+100")  # 고정 위치에서 시작
        self.root.attributes('-topmost', True)
        self.root.configure(bg='#4CAF50')  # 기본 녹색
        self.root.overrideredirect(True)  # 타이틀바 제거
        
        # 상태 헤더 (드래그 핸들)
        header_frame = tk.Frame(self.root, bg='#2E7D32', height=20, cursor='fleur')
        header_frame.pack(fill=tk.X)
        header_frame.pack_propagate(False)
        
        self.status_icon = tk.Label(header_frame, text="🟢", bg='#2E7D32', fg='white', font=('Arial', 10), cursor='fleur')
        self.status_icon.pack(side=tk.LEFT, padx=3)
        
        self.header_text = tk.Label(header_frame, text="텍스트 추출기", bg='#2E7D32', fg='white', font=('Arial', 8, 'bold'), cursor='fleur')
        self.header_text.pack(side=tk.LEFT)
        
        self.counter_label = tk.Label(header_frame, text="0개", bg='#2E7D32', fg='white', font=('Arial', 7), cursor='fleur')
        self.counter_label.pack(side=tk.RIGHT, padx=3)
        
        # 드래그 이벤트 바인딩
        header_frame.bind('<Button-1>', self.start_drag)
        header_frame.bind('<B1-Motion>', self.on_drag)
        header_frame.bind('<ButtonRelease-1>', self.stop_drag)
        
        self.status_icon.bind('<Button-1>', self.start_drag)
        self.status_icon.bind('<B1-Motion>', self.on_drag)
        self.status_icon.bind('<ButtonRelease-1>', self.stop_drag)
        
        self.header_text.bind('<Button-1>', self.start_drag)
        self.header_text.bind('<B1-Motion>', self.on_drag)
        self.header_text.bind('<ButtonRelease-1>', self.stop_drag)
        
        self.counter_label.bind('<Button-1>', self.start_drag)
        self.counter_label.bind('<B1-Motion>', self.on_drag)
        self.counter_label.bind('<ButtonRelease-1>', self.stop_drag)
        
        # 메뉴 버튼들
        btn_frame = tk.Frame(self.root, bg='#4CAF50')
        btn_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.btn1 = tk.Button(btn_frame, text="1️⃣ 백그라운드 전체 저장", bg='#66BB6A', fg='white',
                             font=('Arial', 8, 'bold'), command=lambda: self.start_task(1),
                             height=1)
        self.btn1.pack(fill=tk.X, pady=1)
        
        self.btn2 = tk.Button(btn_frame, text="2️⃣ 화면 클릭 선택", bg='#66BB6A', fg='white',
                             font=('Arial', 8, 'bold'), command=lambda: self.start_task(2),
                             height=1)
        self.btn2.pack(fill=tk.X, pady=1)
        
        self.btn3 = tk.Button(btn_frame, text="3️⃣ 기능3 (준비중)", bg='#FFB74D', fg='white',
                             font=('Arial', 8, 'bold'), command=lambda: self.start_task(3),
                             height=1, state='disabled')
        self.btn3.pack(fill=tk.X, pady=1)
        
        self.btn4 = tk.Button(btn_frame, text="4️⃣ 기능4 (준비중)", bg='#FFB74D', fg='white',
                             font=('Arial', 8, 'bold'), command=lambda: self.start_task(4),
                             height=1, state='disabled')
        self.btn4.pack(fill=tk.X, pady=1)
        
        # 정지 버튼 (처음엔 숨김)
        self.stop_btn = tk.Button(btn_frame, text="⏹️ 정지", bg='#f44336', fg='white',
                                 font=('Arial', 9, 'bold'), command=self.stop_task,
                                 height=1)
        
        self.btn5 = tk.Button(btn_frame, text="5️⃣ 종료", bg='#757575', fg='white',
                             font=('Arial', 8, 'bold'), command=self.exit_app,
                             height=1)
        self.btn5.pack(fill=tk.X, pady=1)
        
        # 마우스 이벤트 (메뉴 활성화용)
        self.root.bind('<Enter>', self.on_mouse_enter)
        self.root.bind('<Leave>', self.on_mouse_leave)
        
        # 정기적 상태 업데이트
        self.update_status()
        
        # 마우스 추적 시작
        self.start_mouse_tracking()
        
        # 5초 후 자동 숨김 시작
        self.schedule_hide()
    
    def start_mouse_tracking(self):
        """개선된 마우스 움직임 추적"""
        def track_mouse():
            last_significant_move = time.time()
            movement_threshold = 50  # 50픽셀 이상 움직여야 의미있는 움직임
            
            while True:
                try:
                    current_pos = pyautogui.position()
                    current_time = time.time()
                    
                    # 의미있는 움직임인지 체크
                    if self.last_mouse_pos != (0, 0):
                        distance = ((current_pos[0] - self.last_mouse_pos[0])**2 + 
                                  (current_pos[1] - self.last_mouse_pos[1])**2)**0.5
                        
                        if distance > movement_threshold:
                            last_significant_move = current_time
                            
                            # 메뉴가 숨어있고, 1초 이상 지났을 때만 표시
                            if (not self.menu_visible and 
                                current_time - last_significant_move < 1):
                                self.root.after(0, self.show_menu)
                    
                    self.last_mouse_pos = current_pos
                    time.sleep(0.5)  # 500ms 간격으로 체크 (부하 감소)
                    
                except Exception as e:
                    print(f"마우스 추적 오류: {e}")
                    time.sleep(1)
        
        self.mouse_tracker = threading.Thread(target=track_mouse, daemon=True)
        self.mouse_tracker.start()
    
    def schedule_hide(self):
        """5초 후 메뉴 숨김"""
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
        self.hide_timer = self.root.after(5000, self.hide_menu)
    
    def hide_menu(self):
        """메뉴 숨김"""
        if not self.extractor.running:  # 실행 중이 아닐 때만 숨김
            self.root.withdraw()
            self.menu_visible = False
    
    def show_menu(self):
        """메뉴 다시 표시"""
        if not self.menu_visible:
            self.root.deiconify()
            self.root.lift()  # 최상위로
            self.menu_visible = True
        self.schedule_hide()  # 다시 5초 타이머 시작
    
    def on_mouse_enter(self, event=None):
        """메뉴에 마우스 진입"""
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
        if not self.menu_visible:
            self.show_menu()
    
    def on_mouse_leave(self, event=None):
        """메뉴에서 마우스 나감"""
        self.schedule_hide()
    
    def start_drag(self, event):
        """드래그 시작"""
        self.dragging = True
        self.drag_start_x = event.x_root - self.root.winfo_x()
        self.drag_start_y = event.y_root - self.root.winfo_y()
    
    def on_drag(self, event):
        """드래그 중"""
        if self.dragging:
            x = event.x_root - self.drag_start_x
            y = event.y_root - self.drag_start_y
            self.root.geometry(f"+{x}+{y}")
    
    def stop_drag(self, event):
        """드래그 종료"""
        self.dragging = False
    
    def start_mouse_tracking(self):
        """마우스 추적 시작 (개선된 버전)"""
        def track_mouse():
            last_show_time = 0
            while True:
                try:
                    current_pos = pyautogui.position()
                    current_time = time.time()
                    
                    # 마우스가 움직였고, 마지막 표시 후 0.5초 이상 지났을 때
                    if (current_pos != self.last_mouse_pos and 
                        current_time - last_show_time > 0.5 and 
                        not self.menu_visible):
                        
                        self.last_mouse_pos = current_pos
                        self.root.after(0, self.show_menu)  # 메인 스레드에서 실행
                        last_show_time = current_time
                    
                    time.sleep(0.2)  # 200ms 간격으로 체크
                except Exception as e:
                    print(f"마우스 추적 오류: {e}")
                    time.sleep(1)
        
        self.mouse_tracker = threading.Thread(target=track_mouse, daemon=True)
        self.mouse_tracker.start()
    
    def show_menu(self):
        """메뉴 표시 (마우스 위치 근처)"""
        # 마우스 위치에서 약간 떨어진 곳에 메뉴 표시
        mouse_x, mouse_y = pyautogui.position()  # 실시간 마우스 위치
        menu_x = mouse_x + 20  # 마우스 오른쪽 20px
        menu_y = mouse_y + 20  # 마우스 아래쪽 20px
        
        # 화면 경계 체크
        screen_width = 1920  # 기본값
        screen_height = 1080  # 기본값
        
        try:
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
        except:
            pass
        
        if menu_x + 180 > screen_width:  # 메뉴 너비 180px
            menu_x = mouse_x - 200
        if menu_y + 180 > screen_height:  # 메뉴 높이 180px (늘림)
            menu_y = mouse_y - 200
        
        # 강제로 위치 업데이트
        self.root.geometry(f"180x180+{menu_x}+{menu_y}")
        self.root.deiconify()
        self.root.lift()  # 최상위로
        self.menu_visible = True
        
        # 5초 후 자동 숨김
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
        self.hide_timer = self.root.after(5000, self.hide_menu)
    
    def hide_menu(self):
        """메뉴 숨김"""
        if not self.extractor.running:  # 실행 중이 아닐 때만 숨김
            self.root.withdraw()
            self.menu_visible = False
    
    def on_mouse_enter(self, event=None):
        """메뉴에 마우스 진입"""
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
    
    def on_mouse_leave(self, event=None):
        """메뉴에서 마우스 나감"""
        if self.hide_timer:
            self.root.after_cancel(self.hide_timer)
        self.hide_timer = self.root.after(5000, self.hide_menu)
    
    def start_task(self, task_type):
        """작업 시작"""
        if self.extractor.running:
            return
        
        # UI 변경 - 빨간색 실행 모드
        self.root.configure(bg='#f44336')
        self.status_icon.configure(text="🔴", bg='#d32f2f')
        self.header_text.configure(bg='#d32f2f')
        self.counter_label.configure(bg='#d32f2f')
        
        # 버튼 비활성화
        self.btn1.configure(state='disabled', bg='#888888')
        self.btn2.configure(state='disabled', bg='#888888')
        
        # 정지 버튼 표시
        self.btn5.pack_forget()
        self.stop_btn.pack(fill=tk.X, pady=1)
        self.btn5.pack(fill=tk.X, pady=1)
        
        # 작업별 실행
        if task_type == 1:
            self.header_text.configure(text="1번: 백그라운드 저장 중")
            self.background_thread = threading.Thread(target=self.extractor.monitor_fullscreen, daemon=True)
            self.background_thread.start()
            
        elif task_type == 2:
            coords = self.get_region_by_screenshot()
            if not coords:
                self.stop_task()
                return
            self.header_text.configure(text="2번: 화면 선택 저장 중")
            self.background_thread = threading.Thread(target=self.extractor.monitor_region, args=(coords,), daemon=True)
            self.background_thread.start()
            
        elif task_type == 3:
            tk.messagebox.showinfo("준비중", "3번 기능은 준비중입니다!")
            self.stop_task()
            
        elif task_type == 4:
            tk.messagebox.showinfo("준비중", "4번 기능은 준비중입니다!")
            self.stop_task()
    
    def get_region_by_screenshot(self):
        """화면 스크린샷에서 영역 선택"""
        # 메뉴 임시 숨김
        menu_was_visible = self.root.winfo_viewable()
        if menu_was_visible:
            self.root.withdraw()
        
        time.sleep(0.5)  # 메뉴가 사라질 시간 대기
        
        # 전체 화면 스크린샷
        screenshot = pyautogui.screenshot()
        
        # 선택 창 생성
        selection_window = tk.Toplevel()
        selection_window.title("화면에서 영역 선택")
        selection_window.attributes('-fullscreen', True)
        selection_window.attributes('-topmost', True)
        selection_window.configure(bg='black', cursor='crosshair')
        
        # 스크린샷을 tkinter에 맞게 변환
        from PIL import ImageTk
        
        # 화면 크기 가져오기
        screen_width = selection_window.winfo_screenwidth()
        screen_height = selection_window.winfo_screenheight()
        
        # 스크린샷 리사이즈 (필요시)
        if screenshot.size != (screen_width, screen_height):
            screenshot = screenshot.resize((screen_width, screen_height))
        
        photo = ImageTk.PhotoImage(screenshot)
        
        # 캔버스에 스크린샷 표시
        canvas = tk.Canvas(selection_window, 
                          width=screen_width, 
                          height=screen_height,
                          highlightthickness=0)
        canvas.pack()
        canvas.create_image(0, 0, anchor=tk.NW, image=photo)
        
        # 선택 영역 변수
        selected_region = None
        start_x = start_y = end_x = end_y = 0
        selection_rect = None
        
        def on_click(event):
            nonlocal start_x, start_y, selection_rect
            start_x, start_y = event.x, event.y
            if selection_rect:
                canvas.delete(selection_rect)
        
        def on_drag(event):
            nonlocal selection_rect, end_x, end_y
            end_x, end_y = event.x, event.y
            if selection_rect:
                canvas.delete(selection_rect)
            
            # 선택 영역 그리기 (좌표 표시 제거)
            selection_rect = canvas.create_rectangle(
                start_x, start_y, end_x, end_y,
                outline='red', width=3
            )
        
        def on_release(event):
            nonlocal selected_region
            if abs(end_x - start_x) > 20 and abs(end_y - start_y) > 20:
                # 좌표 정렬
                x1 = min(start_x, end_x)
                y1 = min(start_y, end_y)
                x2 = max(start_x, end_x)
                y2 = max(start_y, end_y)
                selected_region = (x1, y1, x2, y2)
                selection_window.destroy()
            else:
                canvas.create_text(
                    screen_width//2, 50,
                    text="❌ 너무 작은 영역입니다! 다시 드래그하세요.",
                    fill='red', font=('Arial', 16, 'bold'),
                    tags='error'
                )
                selection_window.after(2000, lambda: canvas.delete('error'))
        
        def on_escape(event):
            selection_window.destroy()
        
        # 이벤트 바인딩
        canvas.bind('<Button-1>', on_click)
        canvas.bind('<B1-Motion>', on_drag)
        canvas.bind('<ButtonRelease-1>', on_release)
        selection_window.bind('<Escape>', on_escape)
        
        # 안내 텍스트
        canvas.create_text(
            screen_width//2, 30,
            text="🖱️ 드래그하여 모니터링할 영역을 선택하세요 (ESC: 취소)",
            fill='white', font=('Arial', 16, 'bold')
        )
        
        # 창이 닫힐 때까지 대기
        selection_window.wait_window()
        
        # 메뉴 다시 표시
        if menu_was_visible:
            self.root.deiconify()
        
        return selected_region
    
    def stop_task(self):
        """작업 중지"""
        self.extractor.stop_monitoring()
        
        # UI 복원 - 녹색 대기 모드
        self.root.configure(bg='#4CAF50')
        self.status_icon.configure(text="🟢", bg='#2E7D32')
        self.header_text.configure(text="텍스트 추출기", bg='#2E7D32')
        self.counter_label.configure(bg='#2E7D32')
        
        # 버튼 활성화
        self.btn1.configure(state='normal', bg='#66BB6A')
        self.btn2.configure(state='normal', bg='#66BB6A')
        
        # 정지 버튼 숨김
        self.stop_btn.pack_forget()
    
    def update_status(self):
        """상태 업데이트"""
        self.counter_label.configure(text=f"{self.extractor.extracted_count}개")
        self.root.after(2000, self.update_status)
    
    def exit_app(self):
        """프로그램 종료 (실행 중이어도 강제 종료)"""
        if self.extractor.running:
            print("🛑 실행 중인 작업을 중지하고 종료합니다...")
            self.extractor.stop_monitoring()
        
        print("👋 프로그램 종료")
        self.root.quit()
        self.root.destroy()
    
    def run(self):
        """메뉴 실행"""
        print("🎛️ 드래그 가능한 메뉴 시작!")
        print("🖱️ 헤더를 드래그하여 메뉴를 이동할 수 있습니다")
        print("📋 메뉴:")
        print("  1️⃣ 백그라운드 전체 저장")
        print("  2️⃣ 화면 클릭 선택 (스크린샷 방식)")
        print("  3️⃣ 기능3 (준비중)")
        print("  4️⃣ 기능4 (준비중)")
        print("  5️⃣ 종료")
        print("🟢 녹색: 대기 중 | 🔴 빨간색: 실행 중")
        
        self.root.mainloop()

def main():
    print("=" * 50)
    print("     드래그 가능한 백그라운드 텍스트 추출기")
    print("=" * 50)
    print("\n✅ 헤더 드래그로 메뉴 이동 가능")
    print("✅ 화면 스크린샷에서 영역 선택")
    print("✅ 백그라운드 텍스트 저장")
    print("\n" + "=" * 50)
    
    extractor = BackgroundTextExtractor()
    menu = MouseFollowingMenu(extractor)
    menu.run()

if __name__ == "__main__":
    main()