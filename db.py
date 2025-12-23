import mysql.connector

def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Tannu@1412",  # put your MySQL password if any
        database="ecommerce_db"
    )
