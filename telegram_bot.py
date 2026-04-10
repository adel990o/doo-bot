import os
import requests
import time
import json
from dotenv import load_dotenv
from datetime import datetime

# ============================================================
# تحميل المتغيرات السرية من ملف .env
# ============================================================
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
LAST_UPDATE_ID = 0

# التحقق من وجود المفاتيح
if not BOT_TOKEN:
    print("❌ خطأ: لم يتم العثور على BOT_TOKEN في ملف .env")
    exit(1)
if not GROQ_API_KEY:
    print("❌ خطأ: لم يتم العثور على GROQ_API_KEY في ملف .env")
    exit(1)

# ============================================================
# المتغيرات العامة
# ============================================================
conversation_history = {}
MAX_HISTORY = 10
MAX_RETRIES = 3

# نماذج Groq المتاحة
AVAILABLE_MODELS = {
    "1": {"name": "llama-3.3-70b-versatile", "desc": "Llama 3.3 70B - الأقوى"},
    "2": {"name": "llama-3.1-8b-instant", "desc": "Llama 3.1 8B - الأسرع"},
    "3": {"name": "gemma2-9b-it", "desc": "Gemma 2 9B - من Google"}
}
CURRENT_MODEL = "llama-3.3-70b-versatile"

# ============================================================
# دوال مساعدة
# ============================================================
def log_message(chat_id, text, is_user=True):
    try:
        with open("bot_log.txt", "a", encoding="utf-8") as f:
            role = "مستخدم" if is_user else "بوت"
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"[{timestamp}] [{role}] {chat_id}: {text}\n")
    except:
        pass

def get_conversation_context(chat_id, user_message):
    if chat_id not in conversation_history:
        conversation_history[chat_id] = []
    
    conversation_history[chat_id].append({"role": "user", "content": user_message})
    
    if len(conversation_history[chat_id]) > MAX_HISTORY * 2:
        conversation_history[chat_id] = conversation_history[chat_id][-MAX_HISTORY * 2:]
    
    context = ""
    for msg in conversation_history[chat_id][:-1]:
        role = "المستخدم" if msg["role"] == "user" else "المساعد"
        context += f"{role}: {msg['content']}\n"
    
    return context

def save_assistant_response(chat_id, response):
    if chat_id not in conversation_history:
        conversation_history[chat_id] = []
    conversation_history[chat_id].append({"role": "assistant", "content": response})

def clear_conversation(chat_id):
    if chat_id in conversation_history:
        conversation_history[chat_id] = []
        return True
    return False

# ============================================================
# دوال الذكاء الاصطناعي
# ============================================================
def get_ai_response(message, chat_id=None):
    if not message or not message.strip():
        return "الرجاء كتابة سؤال أو رسالة."
    
    context = ""
    if chat_id:
        context = get_conversation_context(chat_id, message)
    
    if context:
        full_message = f"المحادثة السابقة:\n{context}\nالمستخدم: {message}\nالمساعد:"
    else:
        full_message = message
    
    try:
        url = "https://api.groq.com/openai/v1/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": CURRENT_MODEL,
            "messages": [
                {"role": "system", "content": "أنت مساعد ذكي ودود يتحدث العربية. أجب بشكل مفيد ومختصر وواضح."},
                {"role": "user", "content": full_message}
            ],
            "temperature": 0.7,
            "max_tokens": 600
        }
        
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("choices") and len(data["choices"]) > 0:
                reply = data["choices"][0]["message"]["content"]
                if reply.startswith("المساعد:"):
                    reply = reply.replace("المساعد:", "").strip()
                return reply if reply else "عذرًا، لم أتلق ردًا."
            return "عذرًا، لم أستطع معالجة الطلب."
        else:
            try:
                error_data = response.json()
                error_msg = error_data.get("error", {}).get("message", str(response.status_code))
            except:
                error_msg = response.text[:100]
            return f"⚠️ خطأ {response.status_code}: {error_msg}"
            
    except requests.exceptions.Timeout:
        return "⏰ استغرق الطلب وقتًا طويلاً. حاول مرة أخرى."
    except requests.exceptions.ConnectionError:
        return "📡 مشكلة في الاتصال بالإنترنت. تحقق من اتصالك."
    except Exception as e:
        return f"⚠️ خطأ تقني: {str(e)[:80]}"

def get_ai_response_with_retry(message, chat_id=None):
    for attempt in range(MAX_RETRIES):
        result = get_ai_response(message, chat_id)
        
        if not result.startswith("⚠️ خطأ") and not result.startswith("📡") and not result.startswith("⏰"):
            if chat_id:
                save_assistant_response(chat_id, result)
            return result
        
        if attempt == MAX_RETRIES - 1:
            return result
        
        time.sleep(2)
    
    return "⚠️ عذرًا، الخدمة غير متاحة حاليًا. حاول لاحقًا."

# ============================================================
# دوال تيليجرام
# ============================================================
def send_message(chat_id, text, parse_mode=None):
    if not text:
        return
    
    if len(text) > 4000:
        for i in range(0, len(text), 4000):
            part = text[i:i+4000]
            _send_single_message(chat_id, part, parse_mode)
    else:
        _send_single_message(chat_id, text, parse_mode)

def _send_single_message(chat_id, text, parse_mode=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"خطأ في الإرسال: {e}")

def send_chat_action(chat_id, action="typing"):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendChatAction"
        payload = {"chat_id": chat_id, "action": action}
        requests.post(url, json=payload, timeout=5)
    except:
        pass

def handle_update(update):
    global LAST_UPDATE_ID, CURRENT_MODEL
    
    if not update or "message" not in update:
        return
    
    message = update["message"]
    chat_id = message.get("chat", {}).get("id")
    user_name = message.get("chat", {}).get("first_name", "مستخدم")
    
    if not chat_id:
        return
    
    if "photo" in message:
        send_message(chat_id, "📸 شكرًا على الصورة! حاليًا لا أستطيع رؤية الصور.")
        return
    
    if "text" not in message:
        send_message(chat_id, "⚠️ أرجو إرسال نص فقط.")
        return
    
    text = message["text"].strip()
    
    if not text:
        send_message(chat_id, "⚠️ الرجاء كتابة رسالة.")
        return
    
    log_message(chat_id, text, True)
    
    # معالجة الأوامر
    if text == "/start":
        welcome = f"""🤖 *مرحبًا بك {user_name}!*

أنا بوت ذكي يعمل بتقنية Llama 3.3 من Groq.

📖 *الأوامر المتاحة:*
/start - بدء البوت
/help - عرض المساعدة
/about - معلومات عن البوت
/clear - مسح تاريخ المحادثة
/model - عرض النموذج المستخدم
/models - تغيير النموذج

💡 أتذكر آخر {MAX_HISTORY} رسائل في محادثتك!"""
        send_message(chat_id, welcome, parse_mode="Markdown")
        return
    
    if text == "/help":
        help_text = f"""📖 *قائمة الأوامر المتاحة:*

/start - بدء البوت
/help - عرض هذه المساعدة
/about - معلومات عن البوت
/clear - مسح تاريخ المحادثة
/model - عرض النموذج المستخدم
/models - تغيير النموذج

*ملاحظة:* البوت يتذكر آخر {MAX_HISTORY} رسائل!"""
        send_message(chat_id, help_text, parse_mode="Markdown")
        return
    
    if text == "/about":
        about_text = f"""🤖 *عن البوت*

📌 الإصدار: 2.0
🧠 النموذج: {CURRENT_MODEL}
⚡ المصدر: Groq API (مجاني)
💾 ذاكرة: {MAX_HISTORY} رسالة لكل مستخدم

*المميزات:*
- يتذكر تاريخ المحادثة
- إعادة محاولة تلقائية
- تقسيم الردود الطويلة"""
        send_message(chat_id, about_text, parse_mode="Markdown")
        return
    
    if text == "/clear":
        if clear_conversation(chat_id):
            send_message(chat_id, "🧹 *تم مسح تاريخ المحادثة!*", parse_mode="Markdown")
        else:
            send_message(chat_id, "📭 لا يوجد تاريخ محادثة لمسحه.")
        return
    
    if text == "/model":
        model_text = f"🧠 *النموذج المستخدم:* `{CURRENT_MODEL}`\n💡 استخدم /models لتغييره"
        send_message(chat_id, model_text, parse_mode="Markdown")
        return
    
    if text == "/models":
        models_text = """🤖 *تغيير النموذج:*

أرسل رقم النموذج:

`1` - Llama 3.3 70B (الأقوى)
`2` - Llama 3.1 8B (الأسرع)
`3` - Gemma 2 9B (متوسط)"""
        send_message(chat_id, models_text, parse_mode="Markdown")
        return
    
    if text in ["1", "2", "3"]:
        selected = AVAILABLE_MODELS[text]
        CURRENT_MODEL = selected["name"]
        send_message(chat_id, f"✅ تم تغيير النموذج إلى: *{selected['desc']}*", parse_mode="Markdown")
        return
    
    # معالجة الرسائل العادية
    send_chat_action(chat_id, "typing")
    send_message(chat_id, "⏳ جاري التفكير...")
    ai_response = get_ai_response_with_retry(text, chat_id)
    send_message(chat_id, ai_response)
    log_message(chat_id, ai_response, False)
    
    if update.get("update_id", 0) > LAST_UPDATE_ID:
        LAST_UPDATE_ID = update["update_id"]

def poll_telegram():
    global LAST_UPDATE_ID
    
    print("=" * 50)
    print("🚀 بدء تشغيل البوت المتكامل...")
    print(f"✅ النموذج المستخدم: {CURRENT_MODEL}")
    print(f"💾 ذاكرة المحادثة: {MAX_HISTORY} رسالة")
    print("🛑 اضغط Ctrl + C للإيقاف")
    print("=" * 50)
    print("\nالبوت جاهز!\n")
    
    while True:
        try:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
            params = {"offset": LAST_UPDATE_ID + 1, "timeout": 30}
            response = requests.get(url, params=params, timeout=35)
            
            if response.status_code != 200:
                print(f"⚠️ خطأ: {response.status_code}")
                time.sleep(5)
                continue
            
            data = response.json()
            
            if data.get("ok") and data.get("result"):
                for update in data["result"]:
                    handle_update(update)
                    
        except requests.exceptions.Timeout:
            pass
        except requests.exceptions.ConnectionError:
            print("❌ فقدان الاتصال... أعيد المحاولة بعد 10 ثوانٍ")
            time.sleep(10)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(f"❌ خطأ: {e}")
            time.sleep(5)

def shutdown():
    print("\n" + "=" * 50)
    print("🛑 تم إيقاف البوت.")
    print(f"📊 تم التحدث مع {len(conversation_history)} مستخدم")
    print("=" * 50)

# ============================================================
# تشغيل البوت
# ============================================================
if __name__ == "__main__":
    try:
        poll_telegram()
    except KeyboardInterrupt:
        shutdown()
