"""
Seed Data for Agricultural Store
Populates rich, realistic data for agricultural pesticides, fertilizers, seeds,
units, batches, suppliers, customers, and stock movements.
"""
from __future__ import annotations
from datetime import datetime, date, timedelta
from database.db_manager import DatabaseManager

def seed_database():
    db = DatabaseManager.get_instance()
    with db.connection() as conn:
        cursor = conn.cursor()

        # Check if already seeded (persistent guard prevents re-seeding after data reset)
        cursor.execute("SELECT value FROM settings WHERE key = 'initial_seed_completed'")
        row = cursor.fetchone()
        if row and row[0] == "1":
            print("Initial seed already completed in the past. Skipping seed.")
            return

        cursor.execute("SELECT COUNT(*) FROM products")
        if cursor.fetchone()[0] > 0:
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_seed_completed', '1')")
            print("Database already contains products. Skipping seed.")
            return

        print("Seeding agricultural categories...")
        categories = [
            ("مبيدات حشرية", "INS", "مبيدات مكافحة الحشرات والديدان والمن والتربس"),
            ("مبيدات فطرية", "FUNG", "مبيدات مكافحة البياض الدقيقي والزغبي وأعفان الجذور"),
            ("مبيدات حشائش", "HERB", "مبيدات مكافحة الحشائش العريضة والرفيعة"),
            ("مبيدات أكاروسية", "ACAR", "مبيدات مكافحة الحلم والعنكبوت الأحمر"),
            ("أسمدة ومغذيات ورقية", "FERT", "أسمدة ورقية وعناصر صغرى وكبرى وأحماض أمينية"),
            ("أسمدة أرضية ومحسنات", "SOIL", "أسمدة نتروجينية وفوسفاتية وبوتاسية وهيوميك"),
            ("مخصبات ومنظمات نمو", "GROW", "محفزات تجذير وتزهير وعقد الثمار وسيتوكينين"),
            ("بذور وتقاوي هجين", "SEED", "بذور خضار ومحاصيل حقلية معتمدة"),
            ("مستلزمات رش ووقاية", "TOOL", "رشاشات ظهرية، فلاتر، بدلات أمان، مقاييس")
        ]
        for name, code, desc in categories:
            cursor.execute("INSERT OR IGNORE INTO categories (name, code, description) VALUES (?, ?, ?)",
                           (name, code, desc))

        print("Seeding chemical brands / manufacturers...")
        brands = [
            ("سينجنتا (Syngenta)", "سويسرا", "شركة سينجنتا مصر"),
            ("باير (Bayer CropScience)", "ألمانيا", "باير مصر للاستثمار"),
            ("باسف (BASF)", "ألمانيا", "باسف مصر الكيماوية"),
            ("شورى للكيماويات", "مصر", "مجموعة شورى"),
            ("كفر الزيات للمبيدات (KZ)", "مصر", "شركة كفر الزيات للمبيدات والكيماويات"),
            ("أفريسكو للكيماويات", "الأردن", "المتحدة للتوزيع الزراعي"),
            ("الشركة المالية والصناعية (EFIC)", "مصر", "مصر للأسمدة الفوسفاتية"),
            ("نوفارتس الزراعية", "إسبانيا", "الدلتا للتجارة الزراعية"),
            ("دوبونت كورتيفا (Corteva)", "أمريكا", "كورتيفا أجري ساينس"),
            ("الرواد للأسمدة والمخصبات", "مصر", "الرواد كيميكالز")
        ]
        for name, origin, agent in brands:
            cursor.execute("INSERT OR IGNORE INTO brands (name, origin, agent) VALUES (?, ?, ?)",
                           (name, origin, agent))

        print("Seeding units...")
        units = [
            ("عبوة 1 لتر", "1لتر"),
            ("عبوة 500 مل", "500مل"),
            ("عبوة 250 مل", "250مل"),
            ("عبوة 100 مل", "100مل"),
            ("كيس 1 كجم", "1كجم"),
            ("كيس 500 جم", "500جم"),
            ("شيكارة 25 كجم", "25كجم"),
            ("شيكارة 50 كجم", "50كجم"),
            ("كرتونة (12 عبوة)", "كرتونة"),
            ("قطعة", "قطعة")
        ]
        for name, symbol in units:
            cursor.execute("INSERT OR IGNORE INTO units (name, symbol) VALUES (?, ?)", (name, symbol))

        # Fetch category and brand map
        cursor.execute("SELECT id, name FROM categories")
        cat_map = {row["name"]: row["id"] for row in cursor.fetchall()}

        cursor.execute("SELECT id, name FROM brands")
        brand_map = {row["name"]: row["id"] for row in cursor.fetchall()}

        cursor.execute("SELECT id, name FROM units")
        unit_map = {row["name"]: row["id"] for row in cursor.fetchall()}

        # Seed Suppliers
        print("Seeding suppliers...")
        suppliers = [
            ("SUP-001", "شركة الدلتا للتوزيع الزراعي", "01011223344", "طنطا - شارع الجيش", "موزع معتمد سينجنتا وباير"),
            ("SUP-002", "وكالة النيل للمخصبات والأسمدة", "01233445566", "المنصورة - المنطقة الصناعية", "وكيل كفر الزيات وشورى"),
            ("SUP-003", "مؤسسة بركة للأسمدة والبذور", "01122334455", "دمنهور - الطريق الزراعي", "مستورد تقاوي وبذور معتمدة"),
            ("SUP-004", "الشركة الدولية للكيماويات الزراعية", "01555667788", "السادات - مجمع الصناعات", "مصنع وموزع محلي")
        ]
        for code, name, phone, address, comp in suppliers:
            cursor.execute("INSERT INTO suppliers (code, name, phone, address, company, balance) VALUES (?, ?, ?, ?, ?, 0.0)",
                           (code, name, phone, address, comp))

        # Seed Customers (Farmers and Farm Owners)
        print("Seeding customers...")
        customers = [
            ("CUST-001", "الحاج إبراهيم الدسوقي (مزارع بطاطس)", "0100112233", "قرية ميت حبيب - 15 فدان بطاطس", 1250.0),
            ("CUST-002", "المهندس محمود الشناوي (مزرعة موالح)", "0112233112", "طريق كفر الشيخ - 25 فدان برتقال", 4500.0),
            ("CUST-003", "الأستاذ أحمد فؤاد (صوب خضار)", "0123344119", "قطور - 8 صوب طماطم وخيار", 0.0),
            ("CUST-004", "الحاج رمضان عبد العال (محاصيل حقلية)", "0155511223", "سمنود - 10 أفدنة قمح وذرة", 800.0),
            ("CUST-005", "مزرعة الهدى للإنتاج النباتي", "0109988776", "طريق بلقاس - 50 فدان بنجر سكر", 9200.0)
        ]
        for code, name, phone, address, bal in customers:
            cursor.execute("INSERT INTO customers (code, name, phone, address, balance) VALUES (?, ?, ?, ?, ?)",
                           (code, name, phone, address, bal))

        # Seed Agricultural Products
        # 25 Realistic Products matching agricultural domain and reproducing the screenshot row distribution!
        # Rows in screenshot: some well-stocked (green), some low stock (yellow/red), some out of stock (red)
        today = date.today()

        products_data = [
            # Code, Name, Barcode, Cat, Brand, Active Ingredient, Formulation, Pkg, Unit, Buy, Sell, Min, Stock, ExpiryOffsetMonths
            ("AG-001", "أكتارا 25% WG (مبيد حشري نفاذ)", "6221001001", "مبيدات حشرية", "سينجنتا (Syngenta)", "ثياميثوكسام 25%", "WG حبيبات قابلة للانتشار", "عبوة 250 جم", "عبوة 250 مل", 180.00, 220.00, 20.0, 150.0, 24),
            ("AG-002", "سكور 250 EC (مبيد فطري جهازي)", "6221001002", "مبيدات فطرية", "سينجنتا (Syngenta)", "ديفينوكونازول 250 جم/لتر", "EC مركز قابل للاستحلاب", "عبوة 250 مل", "عبوة 250 مل", 195.00, 240.00, 15.0, 38.0, 18),
            ("AG-003", "كونفيدور 200 SL (مبيد حشري واسع)", "6221001003", "مبيدات حشرية", "باير (Bayer CropScience)", "إميداكلوبريد 20%", "SL مركز قابل للذوبان", "عبوة 1 لتر", "عبوة 1 لتر", 380.00, 450.00, 20.0, 12.0, 14), # low stock
            ("AG-004", "ريدوميل جولد بلس 42.5% WP", "6221001004", "مبيدات فطرية", "سينجنتا (Syngenta)", "ميفينوكسام + نحاس", "WP مسحوق قابل للبلل", "كيس 1 كجم", "كيس 1 كجم", 210.00, 260.00, 50.0, 180.0, 20),
            ("AG-005", "أفيسكت 50% SP (صانعات الأنفاق)", "6221001005", "مبيدات حشرية", "شورى للكيماويات", "ثيوسيكلام هيدروجين أكسالات", "SP مسحوق قابل للذوبان", "كيس 500 جم", "كيس 500 جم", 110.00, 140.00, 40.0, 220.0, 16),
            ("AG-006", "ماتش 5% EC (مانع انسلاخ الديدان)", "6221001006", "مبيدات حشرية", "سينجنتا (Syngenta)", "لوفينورون 5%", "EC مركز قابل للاستحلاب", "عبوة 1 لتر", "عبوة 1 لتر", 320.00, 390.00, 25.0, 85.0, 22),
            ("AG-007", "أورتوس 5% SC (مبيد أكاروسي للعنكبوت)", "6221001007", "مبيدات أكاروسية", "كفر الزيات للمبيدات (KZ)", "فينبيروكسيمات 5%", "SC معلق مركز", "عبوة 500 مل", "عبوة 500 مل", 145.00, 180.00, 30.0, 18.0, 8), # low stock
            ("AG-008", "كبريت ميكروني كفر الزيات 80% WP", "6221001008", "مبيدات فطرية", "كفر الزيات للمبيدات (KZ)", "كبريت زراعي 80%", "WP مسحوق قابل للبلل", "كيس 1 كجم", "كيس 1 كجم", 35.00, 45.00, 100.0, 450.0, 30),
            ("AG-009", "راند آب 48% SL (مبيد حشائش عام)", "6221001009", "مبيدات حشائش", "باير (Bayer CropScience)", "جليفوسات 48%", "SL مركز مائي", "عبوة 1 لتر", "عبوة 1 لتر", 130.00, 165.00, 40.0, 160.0, 24),
            ("AG-010", "سماد سلفات بوتاسيوم 0-0-50+18S", "6221001010", "أسمدة أرضية ومحسنات", "الشركة المالية والصناعية (EFIC)", "أكسيد بوتاسيوم 50% + كبريت", "مسحوق عالي الذوبان", "شيكارة 25 كجم", "شيكارة 25 كجم", 850.00, 980.00, 20.0, 65.0, 36),
            ("AG-011", "سماد يوريا 46.5% نتروجين محبب", "6221001011", "أسمدة أرضية ومحسنات", "الشركة المالية والصناعية (EFIC)", "نتروجين نقي 46.5%", "حبيبات محببة سريعة الذوبان", "شيكارة 50 كجم", "شيكارة 50 كجم", 650.00, 720.00, 30.0, 15.0, 36), # low stock
            ("AG-012", "نترات نشادر 33.5% أسمدة مخصصة", "6221001012", "أسمدة أرضية ومحسنات", "الشركة المالية والصناعية (EFIC)", "نترات نشادر 33.5%", "حبيبات ذوابة", "شيكارة 50 كجم", "شيكارة 50 كجم", 600.00, 680.00, 25.0, 0.0, 36), # OUT OF STOCK
            ("AG-013", "مبيد بستبان 48% EC (كلوربيريفوس)", "6221001013", "مبيدات حشرية", "شورى للكيماويات", "كلوربيريفوس إيثيل 48%", "EC مركز قابل للاستحلاب", "عبوة 1 لتر", "عبوة 1 لتر", 190.00, 235.00, 20.0, 80.0, 18),
            ("AG-014", "سماد إن بي كيه 20-20-20 متوازن", "6221001014", "أسمدة ومغذيات ورقية", "أفريسكو للكيماويات", "نيتروجين 20% فوسفور 20% بوتاسيوم 20%", "بودرة تامة الذوبان", "كيس 1 كجم", "كيس 1 كجم", 75.00, 95.00, 50.0, 22.0, 24), # low stock
            ("AG-015", "كالسيوم بورون معلق مركب ورقي", "6221001015", "أسمدة ومغذيات ورقية", "الرواد للأسمدة والمخصبات", "كالسيوم 15% + بورون 2%", "معلق سائل مركز", "عبوة 1 لتر", "عبوة 1 لتر", 90.00, 120.00, 30.0, 70.0, 24),
            ("AG-016", "هيوميك أسيد 85% بودرة أمريكي", "6221001016", "أسمدة أرضية ومحسنات", "شورى للكيماويات", "حمض الهيوميك + فولفيك + بوتاسيوم", "حبيبات لامعة تامة الذوبان", "كيس 1 كجم", "كيس 1 كجم", 120.00, 155.00, 40.0, 18.0, 36), # low stock
            ("AG-017", "سيلكرون 72% EC (مبيد حشري وأكاروسي)", "6221001017", "مبيدات حشرية", "سينجنتا (Syngenta)", "بروفينوفوس 72%", "EC مركز قابل للاستحلاب", "عبوة 1 لتر", "عبوة 1 لتر", 360.00, 430.00, 15.0, 42.0, 15),
            ("AG-018", "مبيد توبسين إم 70% WP أعفان", "6221001018", "مبيدات فطرية", "باير (Bayer CropScience)", "ثيوفانات ميثيل 70%", "WP مسحوق قابل للبلل", "كيس 1 كجم", "كيس 1 كجم", 280.00, 340.00, 20.0, 7.0, 12), # low stock
            ("AG-019", "مبيد حشائش فيوزيليد ماكس 12.5% EC", "6221001019", "مبيدات حشائش", "سينجنتا (Syngenta)", "فلوازيفوب-بي-بوتيل", "EC مركز لمكافحة الحشائش النجيلية", "عبوة 1 لتر", "عبوة 1 لتر", 310.00, 380.00, 20.0, 60.0, 20),
            ("AG-020", "تقاوي قمح صنف مصر 3 معتمدة", "6221001020", "بذور وتقاوي هجين", "الشركة المالية والصناعية (EFIC)", "تقاوي قمح نقي جيزة 171 / مصر 3", "حبوب معالجة بالمطهرات الفطرية", "شيكارة 30 كجم", "شيكارة 25 كجم", 420.00, 490.00, 25.0, 0.0, 12), # OUT OF STOCK
            ("AG-021", "تقاوي ذرة صفراء هجين فردي 2066", "6221001021", "بذور وتقاوي هجين", "دوبونت كورتيفا (Corteva)", "ذرة هجين عالي الإنتاجية بايونير", "بذور مغلفة معقمة", "شيكارة 5 كجم", "كيس 1 كجم", 550.00, 640.00, 15.0, 32.0, 18),
            ("AG-022", "مبيد نيماتودا فيودان 10% GR محبب", "6221001022", "مبيدات حشرية", "شورى للكيماويات", "أوكساميل 10%", "GR حبيبات نثر أرضي", "شيكارة 10 كجم", "شيكارة 25 كجم", 480.00, 570.00, 15.0, 24.0, 24),
            ("AG-023", "أقراص جيبريليك أسيد 20% منظم نمو", "6221001023", "مخصبات ومنظمات نمو", "نوفارتس الزراعية", "حمض الجبريليك GA3", "أقراص فوّارة", "عبوة 10 أقراص", "قطعة", 80.00, 110.00, 50.0, 140.0, 30),
            ("AG-024", "عناصر صغرى مخلبة إيديتا EDTA", "6221001024", "أسمدة ومغذيات ورقية", "أفريسكو للكيماويات", "حديد + زنك + منجنيز + نحاس", "مخلبي مسحوق ذائب", "كيس 1 كجم", "كيس 1 كجم", 160.00, 195.00, 30.0, 9.0, 24), # low stock
            ("AG-025", "رشاشة ظهرية ضغط عالي 20 لتر", "6221001025", "مستلزمات رش ووقاية", "الرواد للأسمدة والمخصبات", "خزان بولي إيثيلين مقوى مع ذراع نحاس", "أداة رش يدوي للمبيدات والأسمدة", "قطعة واحدة", "قطعة", 320.00, 420.00, 10.0, 18.0, 60)
        ]

        print("Inserting products, batches, and stock movements...")
        for row in products_data:
            code, name, barcode, cat_name, brand_name, active_ing, formulation, pkg, unit_name, buy_p, sell_p, min_s, stock_qty, expiry_offset = row
            cat_id = cat_map.get(cat_name)
            brand_id = brand_map.get(brand_name)
            unit_id = unit_map.get(unit_name)

            cursor.execute("""
                INSERT INTO products (
                    code, name, barcode, category_id, brand_id, active_ingredient,
                    formulation, package_size, base_unit_id, purchase_price,
                    selling_price, min_stock, has_expiry, safety_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """, (code, name, barcode, cat_id, brand_id, active_ing, formulation, pkg, unit_id,
                  buy_p, sell_p, min_s, f"فترة الأمان PHI: 14 يوم. يحفظ في مكان جاف وبارد بعيداً عن متناول الأطفال وأشعة الشمس المباشرة."))
            
            prod_id = cursor.lastrowid

            # Create batches if stock > 0
            if stock_qty > 0:
                expiry_dt = today + timedelta(days=expiry_offset * 30)
                batch_no = f"LOT-{today.year}-{prod_id:03d}"
                cursor.execute("""
                    INSERT INTO batches (
                        product_id, batch_number, expiry_date, quantity_received,
                        quantity_remaining, purchase_cost, supplier_id
                    ) VALUES (?, ?, ?, ?, ?, ?, 1)
                """, (prod_id, batch_no, expiry_dt.strftime("%Y-%m-%d"), stock_qty, stock_qty, buy_p))
                batch_id = cursor.lastrowid

                # Record stock movement
                cursor.execute("""
                    INSERT INTO stock_movements (
                        product_id, batch_id, movement_type, quantity, unit_cost,
                        reference_type, notes, operator
                    ) VALUES (?, ?, 'PURCHASE', ?, ?, 'OPENING_STOCK', 'رصيد افتتاحي للمخزون', 'مدير النظام')
                """, (prod_id, batch_id, stock_qty, buy_p))

        # Seed sample sales invoice
        print("Seeding initial sales and expenses...")
        cursor.execute("""
            INSERT INTO sales_invoices (
                invoice_number, date, customer_id, customer_name, subtotal, discount,
                total, paid_amount, remaining_amount, payment_type, notes
            ) VALUES ('INV-2026-0001', ?, 1, 'الحاج إبراهيم الدسوقي', 1100.0, 50.0, 1050.0, 1050.0, 0.0, 'نقدي', 'فاتورة مبيعات نقدية - رش بطاطس')
        """, (today.strftime("%Y-%m-%d"),))
        inv_id = cursor.lastrowid

        # Insert line: 5 units of AG-001
        cursor.execute("""
            INSERT INTO sales_invoice_lines (
                invoice_id, product_id, batch_id, unit_name, quantity, unit_price,
                unit_cost, total_price, total_cost
            ) VALUES (?, 1, 1, 'عبوة 250 مل', 5.0, 220.0, 180.0, 1100.0, 900.0)
        """, (inv_id,))

        # Record movement for this sale
        cursor.execute("""
            INSERT INTO stock_movements (
                product_id, batch_id, movement_type, quantity, unit_cost,
                reference_type, reference_id, notes, operator
            ) VALUES (1, 1, 'SALE', -5.0, 180.0, 'SALES_INVOICE', ?, 'مبيعات فاتورة رقم INV-2026-0001', 'مدير النظام')
        """, (inv_id,))

        # Update batch remaining
        cursor.execute("UPDATE batches SET quantity_remaining = quantity_remaining - 5 WHERE id = 1")

        # Seed sample expenses
        expenses_sample = [
            ("إيجار المحل", "إيجار مقر المحل والمخزن عن شهر أكتوبر", 3500.0, today.strftime("%Y-%m-%d")),
            ("كهرباء ومياه", "فاتورة كهرباء وإنارة المحل وتشغيل الثلاجة الكيميائية", 420.0, today.strftime("%Y-%m-%d")),
            ("نقل وشحن", "أجرة نقل شحنة أسمدة من كفر الزيات إلى المحل", 650.0, today.strftime("%Y-%m-%d")),
            ("أجور وعمالة", "يومية عمال تحميل وتعتيق شكائر الأسمدة", 500.0, today.strftime("%Y-%m-%d"))
        ]
        for cat, title, amt, dt in expenses_sample:
            cursor.execute("INSERT INTO expenses (category, title, amount, date, notes) VALUES (?, ?, ?, ?, '')",
                           (cat, title, amt, dt))

        cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_seed_completed', '1')")
        print("Database seeded successfully with rich agricultural data!")

if __name__ == "__main__":
    seed_database()
