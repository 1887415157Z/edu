from flask import Flask, render_template, request, jsonify, session
import sqlite3
import smtplib
import random
import time
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'eduvibe_final_v11_fix'

# --- 1. 配置 (请填入你的信息) ---
MAIL_HOST = "smtp.qq.com"
MAIL_USER = "425984509@qq.com" 
MAIL_PASS = "zgaapsbidbpkcaei"    
SENDER_NAME = "EduVibe" 
DB_PATH = 'database.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # 用户表
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  email TEXT UNIQUE, password TEXT, role TEXT)''')
    # 验证码表
    c.execute('''CREATE TABLE IF NOT EXISTS email_codes 
                 (email TEXT PRIMARY KEY, code TEXT, expire_time INTEGER)''')
    # 老师表
    c.execute('''CREATE TABLE IF NOT EXISTS tutors 
                 (user_id INTEGER PRIMARY KEY, name TEXT, school TEXT, major TEXT, 
                  subject TEXT, region TEXT, contact TEXT, intro TEXT, 
                  age INTEGER, degree TEXT, salary TEXT)''')
    # 家长订单表
    c.execute('''CREATE TABLE IF NOT EXISTS parents 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, child_age INTEGER, 
                  grade TEXT, subject TEXT, region TEXT, contact TEXT, 
                  situation TEXT, lesson_time TEXT)''')
    conn.commit()
    conn.close()

# --- 2. 邮件系统 ---
def send_mail(receiver, code, subject_type="认证"):
    content = f"【EduVibe】您的{subject_type}验证码是：{code}，5分钟内有效。"
    msg = MIMEText(content, 'plain', 'utf-8')
    msg['From'] = formataddr((SENDER_NAME, MAIL_USER))
    msg['To'] = receiver
    msg['Subject'] = Header(f"EduVibe {subject_type} Code", 'utf-8')
    try:
        # 优先尝试 465 端口
        server = smtplib.SMTP_SSL(MAIL_HOST, 465, timeout=10)
        server.login(MAIL_USER, MAIL_PASS)
        server.sendmail(MAIL_USER, [receiver], msg.as_string())
        server.quit()
        return True
    except:
        try:
            # 备选 587 端口 (适配部分美国服务器)
            server = smtplib.SMTP(MAIL_HOST, 587, timeout=10)
            server.starttls()
            server.login(MAIL_USER, MAIL_PASS)
            server.sendmail(MAIL_USER, [receiver], msg.as_string())
            server.quit()
            return True
        except Exception as e:
            print("邮件最终发送失败:", e)
            return False

# --- 3. API 接口 ---
@app.route('/api/send_code', methods=['POST'])
def send_code():
    d = request.json
    email, purpose = d.get('email'), d.get('type', '注册')
    if purpose == "重置":
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute("SELECT id FROM users WHERE email = ?", (email,))
        if not c.fetchone(): return jsonify({"status":"error", "message":"邮箱未注册"})
    
    code = str(random.randint(100000, 999999))
    if send_mail(email, code, purpose):
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute("REPLACE INTO email_codes VALUES (?,?,?)", (email, code, int(time.time())+300))
        conn.commit(); conn.close()
        return jsonify({"status":"success"})
    return jsonify({"status":"error", "message":"发信失败，请检查服务器端口"})


@app.route('/api/signup', methods=['POST'])
def signup():
    d = request.json
    # 校验码验证
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT code, expire_time FROM email_codes WHERE email = ?", (d['email'],))
    res = c.fetchone()
    if not res or res[0] != d['code'] or int(time.time()) > res[1]:
        return jsonify({"status":"error", "message":"验证码错误或已失效"})
    
    pw_hash = generate_password_hash(d['password'])
    try:
        # 注册时仅存 email, password, role
        c.execute("INSERT INTO users (email, password, role) VALUES (?,?,?)",
                  (d['email'], pw_hash, d['role']))
        conn.commit(); conn.close()
        return jsonify({"status":"success"})
    except: return jsonify({"status":"error", "message":"该邮箱已被注册"})

@app.route('/api/login', methods=['POST'])
def login():
    d = request.json
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    # 根据 email 查询
    c.execute("SELECT * FROM users WHERE email = ?", (d['email'],))
    u = c.fetchone(); conn.close()
    if u and check_password_hash(u[2], d['password']):
        session['user_id'] = u[0]
        session['role'] = u[3]
        session['email'] = u[1]
        return jsonify({"status":"success", "user":{"email":u[1], "role":u[3]}})
    return jsonify({"status":"error", "message":"邮箱或密码错误"})

@app.route('/api/me')
def me():
    if 'user_id' in session: return jsonify({"logged_in": True, "email": session['email'], "role": session['role']})
    return jsonify({"logged_in": False})

@app.route('/api/logout')
def logout(): session.clear(); return jsonify({"status":"success"})

# --- 4. 老师/家长 业务 API (逻辑完整保留) ---

@app.route('/api/get_my_tutor_info')
def get_my_tutor_info():
    if 'user_id' not in session: return jsonify({})
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT * FROM tutors WHERE user_id = ?", (session['user_id'],))
    r = c.fetchone(); conn.close()
    if r: return jsonify({"name":r[1],"school":r[2],"major":r[3],"subject":r[4],"region":r[5],"contact":r[6],"intro":r[7],"age":r[8],"degree":r[9],"salary":r[10]})
    return jsonify({})


@app.route('/api/register_tutor', methods=['POST'])
def register_tutor():
    if 'user_id' not in session: return jsonify({"status": "fail"}), 403

    d = request.json

    # 【核心修改】后端安全校验：确保关键字段都不为空
    required_fields = ['name', 'school', 'major', 'subject', 'contact', 'intro', 'age', 'degree', 'salary']
    if not all(d.get(f) for f in required_fields):
        return jsonify({"status": "error", "message": "所有信息均为必填项"}), 400

    conn = sqlite3.connect(DB_PATH);
    c = conn.cursor()
    c.execute("REPLACE INTO tutors VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (session['user_id'], d['name'], d['school'], d['major'], d['subject'],
               "", d['contact'], d['intro'], d['age'], d['degree'], d['salary']))
    conn.commit();
    conn.close()
    return jsonify({"status": "success"})

@app.route('/api/save_job', methods=['POST'])
def save_job():
    if 'user_id' not in session: return jsonify({"status":"fail"}), 403
    d = request.json; conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    if d.get('id'):
        c.execute("UPDATE parents SET child_age=?, grade=?, subject=?, region=?, contact=?, situation=?, lesson_time=? WHERE id=? AND user_id=?",
                  (d['child_age'], d['grade'], d['subject'], d['region'], d['contact'], d['situation'], d['lesson_time'], d['id'], session['user_id']))
    else:
        c.execute("INSERT INTO parents (user_id, child_age, grade, subject, region, contact, situation, lesson_time) VALUES (?,?,?,?,?,?,?,?)",
                  (session['user_id'], d['child_age'], d['grade'], d['subject'], d['region'], d['contact'], d['situation'], d['lesson_time']))
    conn.commit(); conn.close(); return jsonify({"status": "success"})

@app.route('/api/get_my_jobs')
def get_my_jobs():
    if 'user_id' not in session: return jsonify([])
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT * FROM parents WHERE user_id = ? ORDER BY id DESC", (session['user_id'],))
    res = c.fetchall(); conn.close()
    return jsonify([{"id":r[0],"age":r[2],"grade":r[3],"subject":r[4],"region":r[5],"contact":r[6],"situation":r[7],"time":r[8]} for r in res])

@app.route('/api/delete_job', methods=['POST'])
def delete_job():
    job_id = request.json.get('id'); conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("DELETE FROM parents WHERE id=? AND user_id=?", (job_id, session['user_id']))
    conn.commit(); conn.close(); return jsonify({"status":"success"})

@app.route('/api/search_tutors')
def search_tutors():
    s = request.args.get('subject', ''); conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT * FROM tutors WHERE subject LIKE ? ORDER BY user_id DESC", (f'%{s}%',))
    res = c.fetchall(); conn.close()
    return jsonify([{"name":r[1],"school":r[2],"major":r[3],"subject":r[4],"contact":r[6],"intro":r[7],"age":r[8],"degree":r[9],"salary":r[10]} for r in res])

@app.route('/api/get_jobs')
def get_jobs():
    conn = sqlite3.connect(DB_PATH); c = conn.cursor()
    c.execute("SELECT * FROM parents ORDER BY id DESC")
    res = c.fetchall(); conn.close()
    return jsonify([{"age":r[2],"grade":r[3],"subject":r[4],"region":r[5],"contact":r[6],"situation":r[7],"time":r[8]} for r in res])


# --- 增加一个秘密路径：一次性查清所有用户、教员、家长单子 ---
@app.route('/secret_admin_view')
def admin_view():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # 查所有账号
    c.execute("SELECT * FROM users")
    users = c.fetchall()

    # 查教员简历
    c.execute("SELECT * FROM tutors")
    tutors = c.fetchall()

    # 查家长发布的单子
    c.execute("SELECT * FROM parents")
    parents = c.fetchall()

    # 查验证码记录（顺便看看最近谁在注册）
    c.execute("SELECT * FROM email_codes")
    codes = c.fetchall()

    conn.close()

    # 简单的 HTML 拼接，加上加粗标签 <b> 方便区分
    return f"""
    <body style='font-family:sans-serif; padding:20px; line-height:1.6;'>
        <h2>EduVibe 数据库概览</h2>
        <p><b>1. 用户基础账号 (users):</b><br> {str(users)}</p>
        <hr>
        <p><b>2. 教员详细资料 (tutors):</b><br> {str(tutors)}</p>
        <hr>
        <p><b>3. 家长需求单子 (parents):</b><br> {str(parents)}</p>
        <hr>
        <p><b>4. 待验证/已发码 (email_codes):</b><br> {str(codes)}</p>
    </body>
    """




# --- 新增：重置密码接口 ---
@app.route('/api/reset_password', methods=['POST'])
def reset_password():
    d = request.json
    conn = sqlite3.connect(DB_PATH);
    c = conn.cursor()

    # 1. 验证码校验
    c.execute("SELECT code, expire_time FROM email_codes WHERE email = ?", (d['email'],))
    res = c.fetchone()
    if not res or res[0] != d['code'] or int(time.time()) > res[1]:
        conn.close()
        return jsonify({"status": "error", "message": "验证码无效或已过期"})

    # 2. 执行密码更新
    new_pw_hash = generate_password_hash(d['password'])
    c.execute("UPDATE users SET password = ? WHERE email = ?", (new_pw_hash, d['email']))

    # 3. 清除已使用的验证码
    c.execute("DELETE FROM email_codes WHERE email = ?", (d['email'],))

    conn.commit();
    conn.close()
    return jsonify({"status": "success"})


@app.route('/')
def index(): return render_template('index.html')

if __name__ == '__main__':
    init_db()
    # 必须写 host='0.0.0.0' 才能让公网访问
    app.run(host='0.0.0.0', port=5000)