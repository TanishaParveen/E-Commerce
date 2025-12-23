from flask import Flask, render_template, request, redirect, session
from db import get_db
import datetime

app = Flask(__name__)
app.secret_key = "ecommerce_secret"

@app.route("/", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                "INSERT INTO users(name, email, password) VALUES(%s, %s, %s)",
                (request.form["name"], request.form["email"], request.form["password"])
            )
            db.commit()
            return redirect("/login")
        except Exception as e:
            db.rollback()
            return f"Error: {str(e)}"
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute(
            "SELECT * FROM users WHERE email=%s",
            (request.form["email"],)
        )
        user = cur.fetchone()

        if user and user["password"] == request.form["password"]:
            session["user_id"] = user["user_id"]
            return redirect("/products")
        return "Invalid credentials"
    return render_template("login.html")

@app.route("/products")
def products():
    if "user_id" not in session:
        return redirect("/login")
        
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM products")
    products = cur.fetchall()
    return render_template("products.html", products=products)

@app.route("/add/<int:pid>")
def add_to_cart(pid):
    if "user_id" not in session:
        return redirect("/login")
        
    db = get_db()
    cur = db.cursor()
    try:
        # Check if product already in cart
        cur.execute("SELECT quantity FROM cart WHERE user_id = %s AND product_id = %s", 
                   (session["user_id"], pid))
        item = cur.fetchone()
        
        if item:
            # Update quantity if product exists
            cur.execute("""
                UPDATE cart SET quantity = quantity + 1 
                WHERE user_id = %s AND product_id = %s
            """, (session["user_id"], pid))
        else:
            # Add new item to cart
            cur.execute(
                """
                INSERT INTO cart(user_id, product_id, quantity) 
                VALUES(%s, %s, 1)
                """,
                (session["user_id"], pid)
            )
        db.commit()
    except Exception as e:
        db.rollback()
        return f"Error: {str(e)}"
        
    return redirect("/cart")

@app.route("/cart")
def cart():
    if "user_id" not in session:
        return redirect("/login")
        
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("""
        SELECT p.product_id, p.name, p.price, c.quantity
        FROM cart c
        JOIN products p ON c.product_id = p.product_id
        WHERE c.user_id = %s
    """, (session["user_id"],))
    items = cur.fetchall()
    
    total = sum(item['price'] * item['quantity'] for item in items)
    
    return render_template("cart.html", items=items, total=total)

@app.route("/remove/<int:pid>")
def remove_from_cart(pid):
    if "user_id" not in session:
        return redirect("/login")
        
    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            DELETE FROM cart 
            WHERE user_id = %s AND product_id = %s
        """, (session["user_id"], pid))
        db.commit()
    except Exception as e:
        db.rollback()
        return f"Error: {str(e)}"
        
    return redirect("/cart")

@app.route("/checkout")
def checkout():
    if "user_id" not in session:
        return redirect("/login")
        
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    try:
        # Start transaction
        db.start_transaction()
        
        # 1. Create order (using a simpler structure without status)
        cur.execute("""
            INSERT INTO orders (user_id, order_date)
            VALUES (%s, NOW())
        """, (session["user_id"],))
        
        order_id = cur.lastrowid
        
        # 2. Create a temporary table to store cart items
        cur.execute("""
            CREATE TEMPORARY TABLE temp_cart_items
            SELECT c.product_id, c.quantity, p.price
            FROM cart c
            JOIN products p ON c.product_id = p.product_id
            WHERE c.user_id = %s
        """, (session["user_id"],))
        
        # 3. Move items from temp table to order_items
        cur.execute("""
            INSERT INTO order_items (order_id, product_id, quantity, price)
            SELECT %s, product_id, quantity, price
            FROM temp_cart_items
        """, (order_id,))
        
        # 4. Update product stock (skipping as the column doesn't exist)
        # Note: If you want to track stock, you'll need to add a 'stock' column to the products table
        pass
        
        # 5. Clear the cart
        cur.execute("""
            DELETE FROM cart 
            WHERE user_id = %s
        """, (session["user_id"],))
        
        # 6. Drop the temporary table
        cur.execute("DROP TEMPORARY TABLE IF EXISTS temp_cart_items")
        
        # 7. Update order total (if the column exists)
        try:
            cur.execute("""
                UPDATE orders 
                SET total_amount = (
                    SELECT COALESCE(SUM(quantity * price), 0)
                    FROM order_items
                    WHERE order_id = %s
                )
                WHERE order_id = %s
            """, (order_id, order_id))
        except Exception as e:
            print(f"Could not update order total: {e}")
        
        # Commit transaction
        db.commit()
        
        return f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>Order Confirmation</title>
                <style>
                    body {{ 
                        font-family: Arial, sans-serif; 
                        text-align: center; 
                        padding: 40px 20px;
                        background-color: #f5f5f5;
                    }}
                    .success-message {{
                        background: white;
                        max-width: 600px;
                        margin: 0 auto;
                        padding: 30px;
                        border-radius: 8px;
                        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                    }}
                    .btn {{
                        display: inline-block;
                        margin-top: 20px;
                        padding: 10px 20px;
                        background-color: #4CAF50;
                        color: white;
                        text-decoration: none;
                        border-radius: 4px;
                    }}
                    .btn:hover {{
                        background-color: #45a049;
                    }}
                    .order-details {{
                        margin: 20px 0;
                        text-align: left;
                        padding: 15px;
                        background-color: #f9f9f9;
                        border-radius: 4px;
                    }}
                </style>
            </head>
            <body>
                <div class="success-message">
                    <h2>🎉 Order Placed Successfully!</h2>
                    <div class="order-details">
                        <p><strong>Order #:</strong> {order_id}</p>
                        <p><strong>Date:</strong> {datetime.datetime.now().strftime('%B %d, %Y %I:%M %p')}</p>
                        <p>Thank you for your purchase! Your order has been received and is being processed.</p>
                    </div>
                    <p>We'll send you shipping confirmation once your item(s) are on their way!</p>
                    <a href="/products" class="btn">Continue Shopping</a>
                </div>
            </body>
            </html>
        """
        
    except Exception as e:
        db.rollback()
        # Clean up temp table if it exists
        try:
            cur.execute("DROP TEMPORARY TABLE IF EXISTS temp_cart_items")
        except:
            pass
            
        return f"""
            <div style="text-align: center; padding: 20px; color: #721c24; background-color: #f8d7da; border: 1px solid #f5c6cb; border-radius: 4px; max-width: 600px; margin: 20px auto;">
                <h3>Error Processing Order</h3>
                <p>{str(e)}</p>
                <p>Please try again or contact support if the problem persists.</p>
                <a href="/cart" style="display: inline-block; margin-top: 10px; padding: 8px 16px; background-color: #6c757d; color: white; text-decoration: none; border-radius: 4px;">Back to Cart</a>
            </div>
        """

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect("/login")

if __name__ == "__main__":
    app.run(debug=True)
