import logging
import random
import time
import json
import os
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options

# ==================== CONFIGURATION ====================
TELEGRAM_BOT_TOKEN = "8024449587:AAE7KNTTedLjFCwHyEJH7Xagh9a5SwpmZWI"
ALLOWED_USER_IDS = [5406953620, 7100808680]  # अपना Telegram ID यहाँ डालें

# Accounts file
ACCOUNTS_FILE = "youtube_accounts.json"

# Bot settings
MAX_REPORTS_PER_USER = 10
MAX_VIDEOS_PER_REQUEST = 5
DELAY_BETWEEN_REPORTS = 10

# Conversation states
SELECTING_ACTION, ENTERING_VIDEOS, SELECTING_REASON, SELECTING_ACCOUNT, CONFIRMING_REPORT = range(5)
ADDING_ACCOUNT_EMAIL, ADDING_ACCOUNT_PASSWORD, ADDING_ACCOUNT_NAME = range(5, 8)
MANAGING_ACCOUNTS = 30

# ==================== LOGGING SETUP ====================
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==================== ACCOUNT MANAGER ====================
class AccountManager:
    def __init__(self, accounts_file):
        self.accounts_file = accounts_file
        self.accounts = self.load_accounts()
    
    def load_accounts(self):
        if os.path.exists(self.accounts_file):
            try:
                with open(self.accounts_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading accounts: {e}")
                return []
        return []
    
    def save_accounts(self):
        try:
            with open(self.accounts_file, 'w') as f:
                json.dump(self.accounts, f, indent=2)
            return True
        except Exception as e:
            logger.error(f"Error saving accounts: {e}")
            return False
    
    def add_account(self, name, email, password):
        new_account = {
            'name': name,
            'email': email,
            'password': password
        }
        self.accounts.append(new_account)
        return self.save_accounts()
    
    def delete_account(self, index):
        if 0 <= index < len(self.accounts):
            deleted_account = self.accounts.pop(index)
            if self.save_accounts():
                return deleted_account
        return None
    
    def get_accounts_list(self):
        return self.accounts
    
    def get_account_buttons(self):
        keyboard = []
        for i, account in enumerate(self.accounts):
            keyboard.append([f"{i+1}. {account['name']}"])
        
        if not self.accounts:
            keyboard.append(["📝 Add First Account"])
        else:
            keyboard.append(["📝 Add New Account"])
            keyboard.append(["🗑️ Delete Account"])
        
        keyboard.append(["🔙 Main Menu"])
        return ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)

# ==================== YOUTUBE REPORTER CLASS ====================
class YouTubeVideoReporter:
    def __init__(self, account_data):
        self.driver = None
        self.account = account_data
        self.setup_driver()
    
    def setup_driver(self):
        chrome_options = Options()
        
        # Desktop mode - NO MOBILE EMULATION
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Add preferences to avoid detection
        prefs = {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "profile.default_content_setting_values.notifications": 2
        }
        chrome_options.add_experimental_option("prefs", prefs)
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            logger.info(f"✅ Chrome driver initialized for {self.account['name']}")
            return True
        except Exception as e:
            logger.error(f"❌ Error initializing Chrome driver: {e}")
            return False

    def login_youtube(self):
        try:
            logger.info(f"🔐 Logging into YouTube with {self.account['name']}...")
            
            # Go to YouTube directly
            self.driver.get("https://www.youtube.com")
            time.sleep(5)
            
            # Try to find and click sign in button
            try:
                sign_in_button = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//a[contains(@href, 'login')] | //button[contains(text(), 'Sign in')] | //yt-button-shape//button"))
                )
                sign_in_button.click()
                time.sleep(3)
                logger.info("Clicked sign in button")
            except:
                logger.info("Could not find sign in button, proceeding with direct login")
            
            # Now go to Google login page
            self.driver.get("https://accounts.google.com/v3/signin/identifier")
            time.sleep(5)
            
            # Enter email
            email_field = WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.NAME, "identifier"))
            )
            email_field.clear()
            email_field.send_keys(self.account['email'])
            time.sleep(2)
            
            # Click next for email
            next_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, "identifierNext"))
            )
            next_button.click()
            time.sleep(5)
            
            # Enter password
            password_field = WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.NAME, "Passwd"))
            )
            password_field.clear()
            password_field.send_keys(self.account['password'])
            time.sleep(2)
            
            # Click next for password
            password_next = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, "passwordNext"))
            )
            password_next.click()
            
            # Wait for login to complete
            time.sleep(10)
            
            # Verify login by checking URL or page content
            current_url = self.driver.current_url
            logger.info(f"Current URL after login: {current_url}")
            
            # Check if login was successful
            if any(keyword in current_url.lower() for keyword in ['myaccount', 'youtube', 'google.com']):
                logger.info(f"✅ Login successful for {self.account['name']}!")
                
                # Go to YouTube to confirm
                self.driver.get("https://www.youtube.com")
                time.sleep(5)
                
                # Check if logged in on YouTube
                try:
                    user_avatar = self.driver.find_element(By.ID, "avatar-btn")
                    if user_avatar:
                        logger.info("✅ Confirmed logged into YouTube!")
                        return True
                except:
                    # Try alternative check
                    try:
                        user_menu = self.driver.find_element(By.XPATH, "//button[@aria-label='Account menu']")
                        if user_menu:
                            logger.info("✅ Confirmed logged into YouTube!")
                            return True
                    except:
                        pass
                
                # If we get here without finding avatar, still return True if URL looks good
                return True
            else:
                logger.error(f"❌ Login may have failed. URL: {current_url}")
                # Take screenshot for debugging
                self.driver.save_screenshot(f"login_failed_{self.account['name']}.png")
                return False
                
        except Exception as e:
            logger.error(f"❌ Login failed for {self.account['name']}: {e}")
            # Take screenshot on error
            try:
                self.driver.save_screenshot(f"login_error_{self.account['name']}.png")
            except:
                pass
            return False

    def report_video(self, video_url, report_reason="spam"):
        try:
            logger.info(f"📹 Reporting video with {self.account['name']}: {video_url}")
            
            # Go to video
            self.driver.get(video_url)
            time.sleep(7)  # Give time for page to load
            
            # Find and click the more actions button (three dots)
            try:
                menu_button = WebDriverWait(self.driver, 15).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, "button[aria-label='More actions']"))
                )
                menu_button.click()
                time.sleep(2)
            except:
                # Try alternative selector
                menu_button = WebDriverWait(self.driver, 15).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='More actions' or contains(@aria-label, 'menu')]"))
                )
                menu_button.click()
                time.sleep(2)
            
            # Find and click Report
            report_button = WebDriverWait(self.driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, "//tp-yt-paper-item[contains(., 'Report')] | //yt-formatted-string[contains(text(), 'Report')]"))
            )
            report_button.click()
            time.sleep(3)
            
            # Select reason
            reasons = {
                "spam": "SPAM",
                "harmful": "HARMFUL",
                "violence": "Violent", 
                "copyright": "COPYRIGHT",
                "harassment": "HARASSMENT"
            }
            
            reason_text = reasons.get(report_reason, "SPAM")
            
            # Click on the reason
            reason_option = WebDriverWait(self.driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, f"//span[contains(text(), '{reason_text}')] | //div[contains(text(), '{reason_text}')]"))
            )
            reason_option.click()
            time.sleep(2)
            
            # Submit report
            submit_button = WebDriverWait(self.driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, "//span[contains(text(), 'Submit')] | //button[contains(., 'Submit')]"))
            )
            submit_button.click()
            time.sleep(3)
            
            logger.info(f"✅ Video reported successfully by {self.account['name']} for: {report_reason}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to report video with {self.account['name']}: {e}")
            # Take screenshot for debugging
            try:
                self.driver.save_screenshot(f"report_error_{self.account['name']}.png")
            except:
                pass
            return False

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
                logger.info(f"🔚 Browser closed for {self.account['name']}")
            except:
                pass

# ==================== TELEGRAM BOT ====================
class TelegramBot:
    def __init__(self):
        self.account_manager = AccountManager(ACCOUNTS_FILE)
        self.application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
        self.setup_handlers()
    
    def is_user_allowed(self, user_id):
        return user_id in ALLOWED_USER_IDS
    
    def get_account_buttons(self):
        return self.account_manager.get_account_buttons()
    
    def get_reason_buttons(self):
        reasons = [
            ["🚫 Spam"], ["☠️ Harmful"], ["🔫 Violence"],
            ["📝 Copyright"], ["😠 Harassment"], ["🔙 Cancel"]
        ]
        return ReplyKeyboardMarkup(reasons, one_time_keyboard=True, resize_keyboard=True)
    
    def get_main_menu_buttons(self):
        actions = [
            ["📹 Report Video"], 
            ["👥 Manage Accounts"],
            ["❓ Help"]
        ]
        return ReplyKeyboardMarkup(actions, one_time_keyboard=True, resize_keyboard=True)
    
    def get_manage_accounts_buttons(self):
        buttons = [
            ["📝 Add New Account"],
            ["🗑️ Delete Account"],
            ["📋 List Accounts"],
            ["🔙 Main Menu"]
        ]
        return ReplyKeyboardMarkup(buttons, one_time_keyboard=True, resize_keyboard=True)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        
        if not self.is_user_allowed(user_id):
            await update.message.reply_text("❌ You are not authorized to use this bot.")
            return
        
        welcome_text = """
🤖 YouTube Video Reporter Bot

Commands:
📹 /report - Report videos
👥 /accounts - Manage accounts  
❓ /help - Help info
        """
        await update.message.reply_text(
            welcome_text, 
            reply_markup=self.get_main_menu_buttons()
        )
        return SELECTING_ACTION

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        help_text = """
📖 YouTube Video Reporter Bot

How to use:
1. Add accounts using Manage Accounts
2. Use Report Video to start
3. Select account, reason and paste URLs
4. Confirm and start reporting

Report Reasons:
🚫 Spam - Spam content
☠️ Harmful - Harmful acts  
🔫 Violence - Violent content
📝 Copyright - Copyright issues
😠 Harassment - Harassment
        """
        await update.message.reply_text(help_text)
        return SELECTING_ACTION

    async def manage_accounts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        accounts_count = len(self.account_manager.get_accounts_list())
        
        status_text = f"""
👥 Account Management

Total Accounts: {accounts_count}

Options:
📝 Add New Account
🗑️ Delete Account
📋 List Accounts
        """
        
        await update.message.reply_text(
            status_text,
            reply_markup=self.get_manage_accounts_buttons()
        )
        return MANAGING_ACCOUNTS

    async def list_accounts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        accounts = self.account_manager.get_accounts_list()
        
        if not accounts:
            await update.message.reply_text(
                "❌ No accounts configured.",
                reply_markup=self.get_manage_accounts_buttons()
            )
            return MANAGING_ACCOUNTS
        
        accounts_text = "📋 Configured Accounts:\n\n"
        for i, account in enumerate(accounts, 1):
            accounts_text += f"{i}. {account['name']}\n"
            accounts_text += f"   Email: {account['email']}\n"
            accounts_text += f"   Status: ✅ Ready\n\n"
        
        await update.message.reply_text(
            accounts_text,
            reply_markup=self.get_manage_accounts_buttons()
        )
        return MANAGING_ACCOUNTS

    async def start_add_account(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(
            "📝 Adding New YouTube Account\n\n"
            "Enter account name (e.g., My Account):",
            reply_markup=ReplyKeyboardMarkup([["🔙 Cancel"]], resize_keyboard=True)
        )
        return ADDING_ACCOUNT_NAME

    async def add_account_name(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        account_name = update.message.text
        
        if account_name == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Cancelled.",
                reply_markup=self.get_manage_accounts_buttons()
            )
            return MANAGING_ACCOUNTS
        
        context.user_data['new_account'] = {'name': account_name}
        
        await update.message.reply_text(
            f"✅ Name: {account_name}\n\n"
            "Enter email address:",
            reply_markup=ReplyKeyboardMarkup([["🔙 Cancel"]], resize_keyboard=True)
        )
        return ADDING_ACCOUNT_EMAIL

    async def add_account_email(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        email = update.message.text
        
        if email == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Cancelled.",
                reply_markup=self.get_manage_accounts_buttons()
            )
            return MANAGING_ACCOUNTS
        
        context.user_data['new_account']['email'] = email
        
        await update.message.reply_text(
            f"✅ Email: {email}\n\n"
            "Enter password:",
            reply_markup=ReplyKeyboardMarkup([["🔙 Cancel"]], resize_keyboard=True)
        )
        return ADDING_ACCOUNT_PASSWORD

    async def add_account_password(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        password = update.message.text
        
        if password == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Cancelled.",
                reply_markup=self.get_manage_accounts_buttons()
            )
            return MANAGING_ACCOUNTS
        
        new_account = context.user_data['new_account']
        new_account['password'] = password
        
        if self.account_manager.add_account(new_account['name'], new_account['email'], new_account['password']):
            await update.message.reply_text(
                f"✅ Account Added!\n\n"
                f"Name: {new_account['name']}\n"
                f"Email: {new_account['email']}",
                reply_markup=self.get_manage_accounts_buttons()
            )
        else:
            await update.message.reply_text(
                "❌ Failed to save account.",
                reply_markup=self.get_manage_accounts_buttons()
            )
        
        context.user_data.pop('new_account', None)
        return MANAGING_ACCOUNTS

    async def start_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.user_data.clear()
        
        accounts = self.account_manager.get_accounts_list()
        if not accounts:
            await update.message.reply_text(
                "❌ No accounts configured. Add accounts first.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        
        await update.message.reply_text(
            "👤 Select Account:\n\n" +
            "\n".join([f"{i+1}. {acc['name']}" for i, acc in enumerate(accounts)]),
            reply_markup=self.get_account_buttons()
        )
        return SELECTING_ACCOUNT

    async def select_account(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_input = update.message.text
        
        if user_input == "🔙 Main Menu":
            await update.message.reply_text(
                "↩️ Main menu.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        
        if user_input in ["📝 Add New Account", "🗑️ Delete Account"]:
            return await self.manage_accounts(update, context)
        
        try:
            accounts = self.account_manager.get_accounts_list()
            if user_input.startswith(tuple(str(i) for i in range(1, len(accounts) + 1))):
                account_index = int(user_input.split('.')[0]) - 1
                selected_account = accounts[account_index]
                context.user_data['selected_account'] = selected_account
                
                await update.message.reply_text(
                    f"✅ Selected: {selected_account['name']}\n\n"
                    "Select Report Reason:",
                    reply_markup=self.get_reason_buttons()
                )
                return SELECTING_REASON
            else:
                await update.message.reply_text("❌ Please select a valid account.")
                return SELECTING_ACCOUNT
                
        except (ValueError, IndexError):
            await update.message.reply_text("❌ Invalid selection. Please try again.")
            return SELECTING_ACCOUNT

    async def select_reason(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_input = update.message.text
        
        if user_input == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Report cancelled.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        
        reason_map = {
            "🚫 Spam": "spam",
            "☠️ Harmful": "harmful", 
            "🔫 Violence": "violence",
            "📝 Copyright": "copyright",
            "😠 Harassment": "harassment"
        }
        
        if user_input in reason_map:
            context.user_data['report_reason'] = reason_map[user_input]
            
            await update.message.reply_text(
                f"✅ Reason: {user_input}\n\n"
                "Now paste YouTube video URLs (one per line):\n\n"
                "Example:\n"
                "https://youtube.com/watch?v=abc123\n"
                "https://youtu.be/xyz789\n\n"
                "Send 'Done' when finished or 'Cancel' to stop.",
                reply_markup=ReplyKeyboardMarkup([["✅ Done"], ["🔙 Cancel"]], resize_keyboard=True)
            )
            context.user_data['video_urls'] = []
            return ENTERING_VIDEOS
        else:
            await update.message.reply_text("❌ Please select a valid reason.")
            return SELECTING_REASON

    async def collect_videos(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_input = update.message.text
        
        if user_input == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Report cancelled.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        
        if user_input == "✅ Done":
            video_urls = context.user_data.get('video_urls', [])
            
            if not video_urls:
                await update.message.reply_text("❌ No video URLs provided.")
                return ENTERING_VIDEOS
            
            if len(video_urls) > MAX_VIDEOS_PER_REQUEST:
                video_urls = video_urls[:MAX_VIDEOS_PER_REQUEST]
                await update.message.reply_text(f"⚠️ Limited to first {MAX_VIDEOS_PER_REQUEST} videos.")
            
            context.user_data['video_urls'] = video_urls
            
            account = context.user_data['selected_account']
            reason = context.user_data['report_reason']
            
            confirm_text = (
                f"📋 Report Summary\n\n"
                f"👤 Account: {account['name']}\n"
                f"📹 Videos: {len(video_urls)}\n" 
                f"🚫 Reason: {reason}\n\n"
                f"Proceed with reporting?"
            )
            
            await update.message.reply_text(
                confirm_text,
                reply_markup=ReplyKeyboardMarkup([["🚀 Start Reporting", "🔙 Cancel"]], resize_keyboard=True)
            )
            return CONFIRMING_REPORT
        
        if user_input.startswith(('http://youtube', 'https://youtube', 'http://youtu.be', 'https://youtu.be')):
            context.user_data['video_urls'].append(user_input)
            count = len(context.user_data['video_urls'])
            await update.message.reply_text(f"✅ Added video {count}\nSend 'Done' when finished or add more URLs.")
            return ENTERING_VIDEOS
        else:
            await update.message.reply_text("❌ Invalid YouTube URL. Please provide valid YouTube links.")
            return ENTERING_VIDEOS

    async def confirm_and_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_input = update.message.text
        
        if user_input == "🔙 Cancel":
            await update.message.reply_text(
                "❌ Report cancelled.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        
        if user_input == "🚀 Start Reporting":
            await update.message.reply_text(
                "🚀 Starting report process... This may take a few minutes.",
                reply_markup=ReplyKeyboardMarkup([["⏹️ Stop Reporting"]], resize_keyboard=True)
            )
            
            await self.run_reporting_sync(update, context)
            
            return SELECTING_ACTION
        
        return CONFIRMING_REPORT

    async def run_reporting_sync(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        try:
            account = context.user_data['selected_account']
            video_urls = context.user_data['video_urls']
            report_reason = context.user_data['report_reason']
            
            # Initialize reporter
            reporter = YouTubeVideoReporter(account)
            
            # Login
            await update.message.reply_text(f"🔐 Logging in with {account['name']}...")
            if not reporter.login_youtube():
                await update.message.reply_text("❌ Login failed. Please check account credentials.")
                reporter.close()
                return
            
            # Report videos
            successful = 0
            total = min(len(video_urls), MAX_REPORTS_PER_USER)
            
            await update.message.reply_text(f"📊 Starting to report {total} videos...")
            
            for i, video_url in enumerate(video_urls[:MAX_REPORTS_PER_USER]):
                if context.user_data.get('stop_reporting'):
                    await update.message.reply_text("⏹️ Reporting stopped by user.")
                    break
                
                await update.message.reply_text(f"📹 Reporting video {i+1}/{total}...")
                
                if reporter.report_video(video_url, report_reason):
                    successful += 1
                    await update.message.reply_text(f"✅ Successfully reported video {i+1}")
                else:
                    await update.message.reply_text(f"❌ Failed to report video {i+1}")
                
                # Delay between reports
                if i < total - 1:
                    delay = random.randint(DELAY_BETWEEN_REPORTS, DELAY_BETWEEN_REPORTS + 10)
                    await update.message.reply_text(f"⏳ Waiting {delay} seconds...")
                    time.sleep(delay)
            
            # Final report
            reporter.close()
            
            result_text = (
                f"🎉 Report Complete!\n\n"
                f"✅ Successful: {successful}\n"
                f"❌ Failed: {total - successful}\n"
                f"📊 Total: {total}"
            )
            
            await update.message.reply_text(
                result_text,
                reply_markup=self.get_main_menu_buttons()
            )
            
        except Exception as e:
            logger.error(f"Reporting error: {e}")
            await update.message.reply_text(f"❌ Error during reporting: {str(e)}")

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        
        if not self.is_user_allowed(user_id):
            await update.message.reply_text("❌ Not authorized.")
            return
        
        text = update.message.text
        
        if text == "📹 Report Video":
            return await self.start_report(update, context)
        elif text == "👥 Manage Accounts":
            return await self.manage_accounts(update, context)
        elif text == "❓ Help":
            return await self.help_command(update, context)
        elif text == "📝 Add New Account":
            return await self.start_add_account(update, context)
        elif text == "📋 List Accounts":
            return await self.list_accounts(update, context)
        elif text == "🔙 Main Menu":
            await update.message.reply_text(
                "↩️ Main menu.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION
        else:
            await update.message.reply_text(
                "Use buttons to interact.",
                reply_markup=self.get_main_menu_buttons()
            )
            return SELECTING_ACTION

    def setup_handlers(self):
        conv_handler = ConversationHandler(
            entry_points=[CommandHandler('start', self.start)],
            states={
                SELECTING_ACTION: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message),
                    CommandHandler('report', self.start_report),
                    CommandHandler('accounts', self.manage_accounts),
                    CommandHandler('help', self.help_command),
                ],
                SELECTING_ACCOUNT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.select_account)
                ],
                SELECTING_REASON: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.select_reason)
                ],
                ENTERING_VIDEOS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.collect_videos)
                ],
                CONFIRMING_REPORT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.confirm_and_report)
                ],
                MANAGING_ACCOUNTS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
                ],
                ADDING_ACCOUNT_NAME: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_account_name)
                ],
                ADDING_ACCOUNT_EMAIL: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_account_email)
                ],
                ADDING_ACCOUNT_PASSWORD: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.add_account_password)
                ],
            },
            fallbacks=[CommandHandler('cancel', self.start)]
        )
        
        self.application.add_handler(conv_handler)

    def run(self):
        logger.info("🤖 Starting YouTube Reporter Bot...")
        self.application.run_polling()

if __name__ == '__main__':
    if TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ Set your bot token first!")
        exit(1)
    
    bot = TelegramBot()
    bot.run()