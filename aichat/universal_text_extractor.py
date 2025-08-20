import pytesseract
from PIL import ImageGrab, Image
import cv2
import numpy as np
import time
from datetime import datetime
import os
import threading

class UniversalTextExtractor:
    def __init__(self):
        # Tesseract 경로 설정
        pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        
        # 설치된 언어 확인
        self.available_languages = pytesseract.get_languages()
        print(f"사용 가능한 언어: {self.available_languages}")
        
        # 주요 언어들 조합 (설치된 것만 사용)
        priority_langs = ['eng', 'kor', 'jpn', 'chi_sim_vert', 'ara', 'rus', 'tha', 'vie']
        self.active_languages = [lang for lang in priority_langs if lang in self.available_languages]
        self.lang_string = '+'.join(self.active_languages)
        
        print(f"활성화된 언어: {self.active_languages}")
        print(f"언어 조합: {self.lang_string}")
        
        self.previous_text = ""
        self.running = False
        self.extracted_count = 0
        
    def capture_screen(self, region=None):
        """화면 캡처"""
        try:
            screenshot = ImageGrab.grab(bbox=region)
            return np.array(screenshot)
        except Exception as e:
            print(f"화면 캡처 오류: {e}")
            return None
    
    def preprocess_image(self, image):
        """이미지 전처리로 OCR 정확도 향상"""
        try:
            # RGB to BGR 변환
            if len(image.shape) == 3 and image.shape[2] == 3:
                bgr_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
                gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
                
            # 노이즈 제거
            denoised = cv2.medianBlur(gray, 3)
            
            # 대비 향상
            enhanced = cv2.convertScaleAbs(denoised, alpha=1.2, beta=10)
            
            # 이진화 (선택적)
            _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            return binary
        except Exception as e:
            print(f"이미지 전처리 오류: {e}")
            return image
    
    def extract_text(self, image):
        """다국어 텍스트 추출"""
        if image is None:
            return ""
            
        try:
            # 이미지 전처리
            processed = self.preprocess_image(image)
            
            # OCR 설정 - 다국어 최적화
            config = '--oem 3 --psm 6 -c preserve_interword_spaces=1'
            
            # 다국어 OCR 실행
            text = pytesseract.image_to_string(
                processed, 
                lang=self.lang_string,
                config=config
            )
            
            # 텍스트 정리
            cleaned_text = text.strip()
            # 불필요한 줄바꿈 제거
            cleaned_text = ' '.join(cleaned_text.split())
            
            return cleaned_text
            
        except Exception as e:
            print(f"OCR 오류: {e}")
            return ""
    
    def is_meaningful_text(self, text):
        """의미있는 텍스트인지 판단"""
        if not text or len(text.strip()) < 3:
            return False
            
        # 너무 많은 특수문자나 숫자만 있는 경우 제외
        alphanumeric_count = sum(1 for c in text if c.isalnum() or c in '가-힣ㄱ-ㅎㅏ-ㅣ一-龯')
        if len(text) > 0 and alphanumeric_count / len(text) < 0.3:
            return False
            
        return True
    
    def save_text(self, text, filename=None):
        """텍스트 파일로 저장"""
        if not self.is_meaningful_text(text):
            return
            
        if filename is None:
            # 기본 저장 경로 - 바탕화면에 저장
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            filename = os.path.join(desktop, "extracted_texts.txt")
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            with open(filename, 'a', encoding='utf-8') as f:
                f.write(f"\n[{timestamp}] 추출 #{self.extracted_count + 1}\n")
                f.write(f"언어: {self.lang_string}\n")
                f.write(f"텍스트: {text}\n")
                f.write("=" * 80 + "\n")
            
            self.extracted_count += 1
            print(f"[{self.extracted_count}] 저장됨: {text[:60]}{'...' if len(text) > 60 else ''}")
            
        except Exception as e:
            print(f"저장 오류: {e}")
    
    def get_active_window_title(self):
        """현재 활성 창 제목 가져오기 (Windows)"""
        try:
            import win32gui
            window = win32gui.GetForegroundWindow()
            return win32gui.GetWindowText(window)
        except:
            return "Unknown"
    
    def start_extraction(self, interval=3, region=None, save_path=None):
        """백그라운드 텍스트 추출 시작"""
        self.running = True
        print("\n" + "=" * 60)
        print("🌍 다국어 텍스트 추출기 시작!")
        print(f"📊 지원 언어: {len(self.active_languages)}개")
        print(f"⏱️  추출 간격: {interval}초")
        print(f"📍 추출 영역: {'전체 화면' if region is None else f'{region}'}")
        print(f"💾 저장 위치: {save_path if save_path else '바탕화면/extracted_texts.txt'}")
        print("🛑 중지하려면 Ctrl+C를 누르세요")
        print("=" * 60)
        
        consecutive_failures = 0
        max_failures = 5
        
        while self.running:
            try:
                # 화면 캡처
                screen = self.capture_screen(region)
                
                if screen is not None:
                    # 텍스트 추출
                    current_text = self.extract_text(screen)
                    
                    # 새로운 텍스트만 저장 (중복 제거)
                    if (current_text and 
                        current_text != self.previous_text and 
                        self.is_meaningful_text(current_text)):
                        
                        self.save_text(current_text, save_path)
                        self.previous_text = current_text
                        consecutive_failures = 0
                    
                    time.sleep(interval)
                else:
                    consecutive_failures += 1
                    if consecutive_failures >= max_failures:
                        print(f"⚠️ 연속 {max_failures}회 화면 캡처 실패. 프로그램을 종료합니다.")
                        break
                
            except KeyboardInterrupt:
                print("\n\n🛑 사용자가 프로그램을 중지했습니다.")
                self.running = False
                break
            except Exception as e:
                print(f"❌ 추출 중 오류: {e}")
                consecutive_failures += 1
                if consecutive_failures >= max_failures:
                    print(f"⚠️ 연속 {max_failures}회 오류 발생. 프로그램을 종료합니다.")
                    break
                time.sleep(interval)
        
        print(f"\n📊 총 {self.extracted_count}개의 텍스트가 추출되었습니다.")
        print("🎉 프로그램이 종료되었습니다.")
    
    def stop_extraction(self):
        """추출 중지"""
        self.running = False

def main():
    print("🌍 Universal Text Extractor")
    print("=" * 50)
    
    extractor = UniversalTextExtractor()
    
    print("\n📋 메뉴:")
    print("1. 전체 화면 모니터링")
    print("2. 특정 영역 모니터링") 
    print("3. 빠른 테스트 (10초간)")
    print("4. 종료")
    
    try:
        choice = input("\n선택하세요 (1-4): ").strip()
        
        if choice == "1":
            print("\n전체 화면 모니터링을 시작합니다...")
            extractor.start_extraction(interval=3)
            
        elif choice == "2":
            print("\n영역을 지정하세요 (픽셀 좌표):")
            try:
                x1 = int(input("시작 X: "))
                y1 = int(input("시작 Y: "))
                x2 = int(input("끝 X: "))
                y2 = int(input("끝 Y: "))
                region = (x1, y1, x2, y2)
                print(f"\n영역 {region} 모니터링을 시작합니다...")
                extractor.start_extraction(interval=3, region=region)
            except ValueError:
                print("❌ 잘못된 좌표입니다.")
                
        elif choice == "3":
            print("\n10초간 빠른 테스트를 시작합니다...")
            start_time = time.time()
            extractor.running = True
            
            while time.time() - start_time < 10 and extractor.running:
                screen = extractor.capture_screen()
                if screen is not None:
                    text = extractor.extract_text(screen)
                    if text and extractor.is_meaningful_text(text):
                        print(f"🔍 발견: {text[:50]}...")
                        extractor.save_text(text)
                time.sleep(2)
            
            print("✅ 테스트 완료!")
            
        elif choice == "4":
            print("👋 프로그램을 종료합니다.")
            
        else:
            print("❌ 잘못된 선택입니다.")
            
    except KeyboardInterrupt:
        print("\n\n🛑 프로그램이 중단되었습니다.")
    except Exception as e:
        print(f"❌ 오류 발생: {e}")

if __name__ == "__main__":
    main()