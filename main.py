# -*- coding: utf-8 -*-
import os, sqlite3, shutil
from datetime import date
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.core.window import Window

Window.softinput_mode = 'below_target'

SCHEMA = '''
CREATE TABLE IF NOT EXISTS barns(id INTEGER PRIMARY KEY, name TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS cycles(id INTEGER PRIMARY KEY AUTOINCREMENT, barn_id INTEGER, start_date TEXT, chicks INTEGER, notes TEXT DEFAULT '', status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS daily(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER, day TEXT, dead INTEGER DEFAULT 0, feed REAL DEFAULT 0, water REAL DEFAULT 0, weight REAL, notes TEXT DEFAULT '', UNIQUE(cycle_id,day));
CREATE TABLE IF NOT EXISTS temps(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER, day TEXT, hour TEXT, temp REAL, notes TEXT DEFAULT '', UNIQUE(cycle_id,day,hour));
CREATE TABLE IF NOT EXISTS money(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER, day TEXT, kind TEXT, item TEXT, amount REAL, notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS care(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER, day TEXT, kind TEXT, item TEXT, notes TEXT DEFAULT '');
'''

class PoultryApp(App):
    title='Poultry Manager'
    def build(self):
        self.db=os.path.join(self.user_data_dir,'poultry_manager.db')
        self.conn=sqlite3.connect(self.db); self.conn.row_factory=sqlite3.Row
        self.conn.executescript(SCHEMA)
        for n in range(1,6): self.conn.execute('INSERT OR IGNORE INTO barns(name) VALUES(?)',(f'العنبر {n}',))
        self.conn.commit()
        self.root=BoxLayout(orientation='vertical', spacing=dp(5), padding=dp(8))
        head=Label(text='🐔 Poultry Manager\nإدارة 5 عنابر - يعمل دون إنترنت',size_hint_y=None,height=dp(58),bold=True,color=(.08,.32,.2,1))
        self.root.add_widget(head)
        nav=GridLayout(cols=3,size_hint_y=None,height=dp(96),spacing=dp(4))
        for title,fn in [('الرئيسية',self.home),('التقارير',self.reports),('نسخة احتياطية',self.backup),('بدء دورة',self.choose_start),('عنابر/دورات',self.cycles),('حول التطبيق',self.about)]:
            nav.add_widget(self.btn(title,fn))
        self.root.add_widget(nav)
        self.body=ScrollView(do_scroll_x=False)
        self.content=GridLayout(cols=1,spacing=dp(7),padding=dp(4),size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))
        self.body.add_widget(self.content); self.root.add_widget(self.body)
        self.home(); return self.root

    def btn(self,text,fn):
        b=Button(text=text,size_hint_y=None,height=dp(46),background_normal='',background_color=(.09,.40,.25,1),color=(1,1,1,1))
        b.bind(on_release=lambda *_:fn()); return b
    def label(self,text,size=16):
        return Label(text=str(text),size_hint_y=None,height=dp(40),color=(.12,.16,.13,1),halign='right',valign='middle')
    def clear(self,title=None):
        self.content.clear_widgets()
        if title:self.content.add_widget(self.label(title,19))
    def msg(self,s):
        p=Popup(title='Poultry Manager',content=Label(text=str(s)),size_hint=(.88,.35)); p.open()
    def field(self,form,name,hint,default='',kind='text'):
        w=TextInput(text=str(default),hint_text=hint,multiline=False,size_hint_y=None,height=dp(46),input_filter=('int' if kind=='int' else ('float' if kind=='float' else None)))
        form[name]=w; return w
    def form_popup(self,title,fields,save):
        box=BoxLayout(orientation='vertical',spacing=dp(6),padding=dp(10))
        sc=ScrollView(); grid=GridLayout(cols=1,spacing=dp(5),size_hint_y=None); grid.bind(minimum_height=grid.setter('height'))
        widgets={}
        for spec in fields:
            name,hint,default,kind=spec
            grid.add_widget(self.label(hint,14))
            if kind.startswith('choice:'):
                w=Spinner(text=default,values=kind.split(':',1)[1].split('|'),size_hint_y=None,height=dp(46))
            else:w=self.field(widgets,name,hint,default,kind)
            widgets[name]=w; grid.add_widget(w)
        sc.add_widget(grid); box.add_widget(sc)
        row=BoxLayout(size_hint_y=None,height=dp(48),spacing=dp(5)); pop=Popup(title=title,content=box,size_hint=(.94,.88))
        def submit(*_):
            try:
                vals={k:(v.text.strip() if hasattr(v,'text') else str(v)) for k,v in widgets.items()}
                save(vals); pop.dismiss()
            except Exception as e:self.msg('راجع البيانات المدخلة: '+str(e))
        row.add_widget(self.btn('حفظ',submit)); row.add_widget(self.btn('إلغاء',pop.dismiss)); box.add_widget(row); pop.open()
    def active_cycles(self):
        return self.conn.execute("SELECT cy.*,b.name FROM cycles cy JOIN barns b ON b.id=cy.barn_id WHERE cy.status='active' ORDER BY b.id").fetchall()
    def home(self):
        self.clear('لوحة التحكم')
        for b in self.conn.execute('SELECT * FROM barns ORDER BY id'):
            cy=self.conn.execute("SELECT * FROM cycles WHERE barn_id=? AND status='active' ORDER BY id DESC LIMIT 1",(b['id'],)).fetchone()
            if cy:
                dead=self.conn.execute('SELECT COALESCE(SUM(dead),0) n FROM daily WHERE cycle_id=?',(cy['id'],)).fetchone()['n']
                text=f"{b['name']}\nبداية الدورة: {cy['start_date']} | البداية: {cy['chicks']} | النافق: {dead} | المتبقي: {max(0,cy['chicks']-dead)}"
                self.content.add_widget(self.label(text))
                self.content.add_widget(self.btn('فتح '+b['name'],lambda cid=cy['id']:self.cycle_page(cid)))
            else:
                self.content.add_widget(self.label(b['name']+' - لا توجد دورة نشطة'))
                self.content.add_widget(self.btn('بدء دورة '+b['name'],lambda bid=b['id']:self.start_cycle(bid)))
    def choose_start(self):
        barns=self.conn.execute('SELECT * FROM barns ORDER BY id').fetchall()
        self.form_popup('اختيار العنبر',[('barn','رقم العنبر','العنبر 1','choice:'+ '|'.join(x['name'] for x in barns))],lambda v:self.start_cycle(int(v['barn'].split()[-1])))
    def start_cycle(self,bid):
        b=self.conn.execute('SELECT * FROM barns WHERE id=?',(bid,)).fetchone()
        def save(v):
            n=int(v['chicks']);
            if n<1:raise ValueError('عدد الكتاكيت يجب أن يكون أكبر من صفر')
            self.conn.execute("UPDATE cycles SET status='closed' WHERE barn_id=? AND status='active'",(bid,))
            self.conn.execute('INSERT INTO cycles(barn_id,start_date,chicks,notes) VALUES(?,?,?,?)',(bid,v['day'],n,v['notes']))
            self.conn.commit(); self.home(); self.msg('تم إنشاء الدورة')
        self.form_popup('بدء دورة - '+b['name'],[('day','تاريخ البداية',str(date.today()),'text'),('chicks','عدد الكتاكيت','1000','int'),('notes','ملاحظات','','text')],save)
    def cycle_page(self,cid):
        cy=self.conn.execute('SELECT cy.*,b.name FROM cycles cy JOIN barns b ON b.id=cy.barn_id WHERE cy.id=?',(cid,)).fetchone()
        if not cy:self.msg('الدورة غير موجودة');return
        t=self.conn.execute('SELECT COALESCE(SUM(dead),0) dead,COALESCE(SUM(feed),0) feed,COALESCE(SUM(water),0) water,AVG(weight) avgw FROM daily WHERE cycle_id=?',(cid,)).fetchone()
        rem=max(0,cy['chicks']-t['dead']); self.clear(f"{cy['name']} - دورة #{cid}")
        self.content.add_widget(self.label(f"المتبقي: {rem} | النافق: {t['dead']} | نسبة النفوق: {t['dead']*100/cy['chicks']:.2f}%"))
        self.content.add_widget(self.label(f"العلف: {t['feed']:.2f} كجم | المياه: {t['water']:.2f} لتر | متوسط الوزن: {t['avgw'] or 0:.1f} جم"))
        actions=[('تسجيل يومي',lambda:self.add_daily(cid,cy['chicks'])),('درجة حرارة كل ساعة',lambda:self.add_temp(cid)),('إضافة مصروف',lambda:self.add_money(cid,'expense')),('إضافة إيراد',lambda:self.add_money(cid,'sale')),('دواء / تحصين',lambda:self.add_care(cid)),('عرض سجلات الدورة',lambda:self.logs(cid)),('إغلاق الدورة',lambda:self.close_cycle(cid))]
        for title,fn in actions:self.content.add_widget(self.btn(title,fn))
        self.content.add_widget(self.btn('العودة للرئيسية',self.home))
    def add_daily(self,cid,chicks):
        def save(v):
            dead=int(v['dead']); feed=float(v['feed'] or 0); water=float(v['water'] or 0); weight=float(v['weight']) if v['weight'] else None
            if min(dead,feed,water)<0 or (weight is not None and weight<0):raise ValueError('القيم لا تقبل السالب')
            old=self.conn.execute('SELECT dead FROM daily WHERE cycle_id=? AND day=?',(cid,v['day'])).fetchone()
            total=self.conn.execute('SELECT COALESCE(SUM(dead),0) n FROM daily WHERE cycle_id=?',(cid,)).fetchone()['n']-(old['dead'] if old else 0)
            if dead>chicks-total:raise ValueError(f'المتاح لهذا اليوم {max(0,chicks-total)}')
            self.conn.execute('''INSERT INTO daily(cycle_id,day,dead,feed,water,weight,notes) VALUES(?,?,?,?,?,?,?) ON CONFLICT(cycle_id,day) DO UPDATE SET dead=excluded.dead,feed=excluded.feed,water=excluded.water,weight=excluded.weight,notes=excluded.notes''',(cid,v['day'],dead,feed,water,weight,v['notes']))
            self.conn.commit(); self.cycle_page(cid)
        self.form_popup('السجل اليومي',[('day','التاريخ',str(date.today()),'text'),('dead','النافق','0','int'),('feed','العلف كجم','0','float'),('water','المياه لتر','0','float'),('weight','متوسط الوزن جرام (اختياري)','','float'),('notes','ملاحظات','','text')],save)
    def add_temp(self,cid):
        def save(v):
            temp=float(v['temp'])
            if not -20<=temp<=60:raise ValueError('درجة الحرارة خارج النطاق')
            self.conn.execute('''INSERT INTO temps(cycle_id,day,hour,temp,notes) VALUES(?,?,?,?,?) ON CONFLICT(cycle_id,day,hour) DO UPDATE SET temp=excluded.temp,notes=excluded.notes''',(cid,v['day'],v['hour'],temp,v['notes']))
            self.conn.commit(); self.cycle_page(cid)
        self.form_popup('تسجيل درجة الحرارة',[('day','التاريخ',str(date.today()),'text'),('hour','الساعة مثال 14:00','08:00','text'),('temp','الحرارة °C','25','float'),('notes','ملاحظات','','text')],save)
    def add_money(self,cid,kind):
        title='مصروف' if kind=='expense' else 'إيراد'
        def save(v):
            amount=float(v['amount'])
            if amount<0:raise ValueError('المبلغ لا يقبل السالب')
            self.conn.execute('INSERT INTO money(cycle_id,day,kind,item,amount,notes) VALUES(?,?,?,?,?,?)',(cid,v['day'],kind,v['item'],amount,v['notes']))
            self.conn.commit(); self.cycle_page(cid)
        self.form_popup('إضافة '+title,[('day','التاريخ',str(date.today()),'text'),('item','البند / الوصف','','text'),('amount','المبلغ بالجنيه','0','float'),('notes','ملاحظات','','text')],save)
    def add_care(self,cid):
        def save(v):
            self.conn.execute('INSERT INTO care(cycle_id,day,kind,item,notes) VALUES(?,?,?,?,?)',(cid,v['day'],v['kind'],v['item'],v['notes']))
            self.conn.commit(); self.cycle_page(cid)
        self.form_popup('دواء أو تحصين',[('day','التاريخ',str(date.today()),'text'),('kind','النوع','تحصين','choice:تحصين|دواء|إجراء بيطري'),('item','الاسم','','text'),('notes','ملاحظات','','text')],save)
    def logs(self,cid):
        self.clear('سجلات الدورة')
        for r in self.conn.execute('SELECT * FROM daily WHERE cycle_id=? ORDER BY day DESC',(cid,)):
            self.content.add_widget(self.label(f"يومي {r['day']} | نافق {r['dead']} | علف {r['feed']} | مياه {r['water']} | وزن {r['weight'] or '-'}"))
        self.content.add_widget(self.label('قراءات الحرارة'))
        for r in self.conn.execute('SELECT * FROM temps WHERE cycle_id=? ORDER BY day DESC,hour DESC',(cid,)):
            self.content.add_widget(self.label(f"{r['day']} {r['hour']} | {r['temp']} °C"))
        self.content.add_widget(self.btn('رجوع للدورة',lambda:self.cycle_page(cid)))
    def cycles(self):
        self.clear('كل الدورات')
        for r in self.conn.execute('SELECT cy.*,b.name FROM cycles cy JOIN barns b ON b.id=cy.barn_id ORDER BY cy.id DESC'):
            self.content.add_widget(self.label(f"{r['name']} | {r['start_date']} | العدد {r['chicks']} | {r['status']}"))
            self.content.add_widget(self.btn('فتح الدورة',lambda cid=r['id']:self.cycle_page(cid)))
    def close_cycle(self,cid):
        self.conn.execute("UPDATE cycles SET status='closed' WHERE id=?",(cid,)); self.conn.commit(); self.home(); self.msg('تم إغلاق الدورة')
    def reports(self):
        self.clear('تقارير الدورات')
        for r in self.conn.execute('''SELECT cy.*,b.name,COALESCE((SELECT SUM(dead) FROM daily WHERE cycle_id=cy.id),0) dead,COALESCE((SELECT SUM(feed) FROM daily WHERE cycle_id=cy.id),0) feed,COALESCE((SELECT SUM(amount) FROM money WHERE cycle_id=cy.id AND kind='expense'),0) expenses,COALESCE((SELECT SUM(amount) FROM money WHERE cycle_id=cy.id AND kind='sale'),0) sales FROM cycles cy JOIN barns b ON b.id=cy.barn_id ORDER BY cy.id DESC'''):
            pct=r['dead']*100/r['chicks'] if r['chicks'] else 0
            self.content.add_widget(self.label(f"{r['name']} - {r['start_date']} ({r['status']})\nالبداية {r['chicks']} | النافق {r['dead']} ({pct:.2f}%) | العلف {r['feed']:.1f} كجم\nمصروف {r['expenses']:.2f} | إيراد {r['sales']:.2f} | الصافي {r['sales']-r['expenses']:.2f}"))
        self.content.add_widget(self.btn('الرئيسية',self.home))
    def backup(self):
        try:
            self.conn.commit(); folder=os.path.join(self.user_data_dir,'backups'); os.makedirs(folder,exist_ok=True)
            dest=os.path.join(folder,'Poultry_Manager_Backup.db')
            shutil.copy2(self.db,dest); self.msg('تم إنشاء نسخة احتياطية داخل مساحة التطبيق: '+dest)
        except Exception as e:self.msg('تعذر إنشاء النسخة: '+str(e))
    def about(self):
        self.clear('حول التطبيق'); self.content.add_widget(self.label('Poultry Manager - نسخة أولية محلية دون إنترنت. البيانات محفوظة داخل التطبيق في SQLite. احتفظ بنسخة احتياطية دورية.'))
    def on_stop(self):
        try:self.conn.commit();self.conn.close()
        except:pass

if __name__=='__main__': PoultryApp().run()
