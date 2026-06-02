import asyncio
import logging
import sqlite3
import random
import time
from telethon import TelegramClient, events, functions, types, Button
from telethon.sessions import StringSession
from telethon.errors import (
    FloodWaitError, 
    UsernameOccupiedError, 
    UsernameInvalidError, 
    AuthKeyDuplicatedError,
    SessionPasswordNeededError
)
import python_socks

# --- الإعدادات الأساسية ---
API_ID = 'YOUR_API_ID'
API_HASH = 'YOUR_API_HASH'
BOT_TOKEN = 'YOUR_BOT_TOKEN'

# إعداد السجلات (Logging)
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename='bot_activity.log'
)

# --- قاعدة البيانات ---
class Database:
    def __init__(self, db_name='pro_accounts.db'):
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.setup()

    def setup(self):
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS accounts 
            (id INTEGER PRIMARY KEY, phone TEXT, session TEXT, proxy TEXT, status TEXT DEFAULT 'active', last_use REAL DEFAULT 0)''')
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS targets 
            (id INTEGER PRIMARY KEY, username TEXT UNIQUE, status TEXT, attempts INTEGER DEFAULT 0)''')
        self.conn.commit()

    def add_account(self, phone, session, proxy=None):
        self.cursor.execute("INSERT INTO accounts (phone, session, proxy) VALUES (?, ?, ?)", (phone, session, proxy))
        self.conn.commit()

    def get_active_accounts(self):
        self.cursor.execute("SELECT * FROM accounts WHERE status = 'active' ORDER BY last_use ASC")
        return self.cursor.fetchall()

    def update_account_status(self, acc_id, status):
        self.cursor.execute("UPDATE accounts SET status = ? WHERE id = ?", (status, acc_id))
        self.conn.commit()

    def update_last_use(self, acc_id):
        self.cursor.execute("UPDATE accounts SET last_use = ? WHERE id = ?", (time.time(), acc_id))
        self.conn.commit()

db = Database()

# --- محرك التليجرام ---
bot = TelegramClient('pro_bot_session', API_ID, API_HASH).start(bot_token=BOT_TOKEN)

# --- نظام تدوير الحسابات والبروكسي ---
def parse_proxy(proxy_str):
    if not proxy_str: return None
    try:
        # format: type:addr:port:user:pass
        p_type, addr, port, user, pwd = proxy_str.split(':')
        return {
            'proxy_type': p_type, # 'socks5', 'http'
            'addr': addr,
            'port': int(port),
            'username': user,
            'password': pwd,
            'rdns': True
        }
    except:
        return None

# --- الوظائف الأساسية ---

async def attempt_claim(client, username, user_id):
    try:
        await client(functions.account.UpdateUsernameRequest(username=username))
        await bot.send_message(user_id, f"🔥 **نجاح باهر!**\nتم حجز اليوزرنيم: @{username}")
        return True
    except UsernameOccupiedError:
        return False
    except FloodWaitError as e:
        logging.warning(f"FloodWait: {e.seconds} seconds")
        return "flood"
    except Exception as e:
        logging.error(f"Error claiming: {e}")
        return False

# --- واجهة المستخدم (Handlers) ---

@bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    buttons = [
        [Button.inline("➕ إضافة حساب", b"add_acc"), Button.inline("📋 قائمة الحسابات", b"list_acc")],
        [Button.inline("🎯 بدء صيد", b"start_catch"), Button.inline("🔄 نقل يوزر", b"start_transfer")],
        [Button.inline("⚙️ الإعدادات", b"settings"), Button.inline("📊 الإحصائيات", b"stats")]
    ]
    await event.respond("🚀 **مرحباً بك في نظام إدارة اليوزرنيمات الاحترافي**\n\nاختر من القائمة أدناه للبدء:", buttons=buttons)

@bot.on(events.CallbackQuery)
async def callback_handler(event):
    data = event.data
    user_id = event.sender_id

    if data == b"add_acc":
        async with bot.conversation(user_id) as conv:
            await conv.send_message("📱 أرسل رقم الهاتف (مثال: +964770...):")
            phone = (await conv.get_response()).text
            
            await conv.send_message("🌐 هل تريد إضافة بروكسي؟ أرسل بصيغة `type:ip:port:user:pass` أو أرسل `skip`:")
            proxy_input = (await conv.get_response()).text
            proxy = None if proxy_input.lower() == 'skip' else proxy_input
            
            temp_client = TelegramClient(StringSession(), API_ID, API_HASH, proxy=parse_proxy(proxy))
            await temp_client.connect()
            
            try:
                await temp_client.send_code_request(phone)
                await conv.send_message("🔢 أرسل كود التحقق:")
                code = (await conv.get_response()).text
                
                try:
                    await temp_client.sign_in(phone, code)
                except SessionPasswordNeededError:
                    await conv.send_message("🔐 هذا الحساب محمي بكلمة سر ثنائية، أرسلها الآن:")
                    pwd = (await conv.get_response()).text
                    await temp_client.sign_in(password=pwd)
                
                session_str = temp_client.session.save()
                db.add_account(phone, session_str, proxy)
                await conv.send_message("✅ **تمت إضافة الحساب والبروكسي بنجاح!**")
            except Exception as e:
                await conv.send_message(f"❌ فشل: {str(e)}")
            finally:
                await temp_client.disconnect()

    elif data == b"list_acc":
        accs = db.get_active_accounts()
        msg = "📋 **الحسابات المسجلة:**\n\n"
        for a in accs:
            msg += f"• {a[1]} | الحالة: {a[4]} | بروكسي: {'✅' if a[3] else '❌'}\n"
        await event.respond(msg)

    elif data == b"start_catch":
        async with bot.conversation(user_id) as conv:
            await conv.send_message("🎯 أرسل اليوزرنيم المراد صيده (بدون @):")
            username = (await conv.get_response()).text.replace('@', '')
            
            await conv.send_message(f"⏳ بدأت عملية الصيد لـ @{username} باستخدام نظام التدوير السريع...")
            asyncio.create_task(run_catcher(username, user_id))

async def run_catcher(username, user_id):
    while True:
        accounts = db.get_active_accounts()
        if not accounts:
            await bot.send_message(user_id, "❌ لا توجد حسابات نشطة للصيد!")
            break
        
        # استخدام عدة حسابات في وقت واحد (Parallel)
        tasks = []
        # نأخذ أول 3 حسابات جاهزة للعمل
        for acc in accounts[:3]:
            tasks.append(process_single_attempt(acc, username, user_id))
        
        results = await asyncio.gather(*tasks)
        
        if True in results: # نجاح
            break
        
        # تأخير ذكي بين الجولات لتجنب حظر IP أو الحسابات
        await asyncio.sleep(random.uniform(1, 3))

async def process_single_attempt(acc, username, user_id):
    acc_id, phone, session_str, proxy_str, status, _ = acc
    proxy = parse_proxy(proxy_str)
    
    client = TelegramClient(StringSession(session_str), API_ID, API_HASH, proxy=proxy)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            db.update_account_status(acc_id, 'unauthorized')
            return False
        
        res = await attempt_claim(client, username, user_id)
        db.update_last_use(acc_id)
        
        if res == "flood":
            # إذا تعرض الحساب لـ FloodWait، نقوم بتعطيله مؤقتاً
            db.update_account_status(acc_id, 'cooldown')
            return False
        return res
    except Exception as e:
        logging.error(f"Acc {phone} Error: {e}")
        return False
    finally:
        await client.disconnect()

@bot.on(events.NewMessage(pattern='/stats'))
async def stats_handler(event):
    accs = db.get_active_accounts()
    await event.respond(f"📊 **إحصائيات النظام:**\n\n- عدد الحسابات النشطة: {len(accs)}\n- حالة الخادم: متصل ✅\n- سرعة الاستجابة: عالية ⚡")

print("--- النظام الاحترافي يعمل الآن ---")
bot.run_until_disconnected()
