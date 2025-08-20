public class UniversalTextExtractor extends AccessibilityService {
    private static final String[] SUPPORTED_PACKAGES = {
        "com.android.chrome", "com.kakao.talk", "com.whatsapp",
        "com.telegram.messenger", "com.facebook.katana"
    };
    
    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        String packageName = event.getPackageName().toString();
        
        // 지원 앱에서만 텍스트 추출
        if (Arrays.asList(SUPPORTED_PACKAGES).contains(packageName)) {
            extractAndSaveText();
        }
    }
    
    private void extractAndSaveText() {
        AccessibilityNodeInfo rootNode = getRootInActiveWindow();
        if (rootNode != null) {
            List<String> textList = new ArrayList<>();
            extractTextRecursively(rootNode, textList);
            
            String combinedText = String.join("\n", textList);
            saveToFile(combinedText);
        }
    }
    
    private void saveToFile(String text) {
        try {
            String timestamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", 
                Locale.getDefault()).format(new Date());
            
            String filename = "extracted_texts.txt";
            FileWriter writer = new FileWriter(new File(getFilesDir(), filename), true);
            writer.append("\n[").append(timestamp).append("]\n");
            writer.append(text).append("\n");
            writer.append("=".repeat(50)).append("\n");
            writer.close();
        } catch (IOException e) {
            e.printStackTrace();
        }
    }
}