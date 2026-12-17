import os
from pathlib import Path
import socket
import ssl
import threading

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / "chatroom_cert.env"

if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)

HOST = os.getenv("CHAT_HOST", "127.0.0.0")
PORT = int(os.getenv("CHAT_PORT", "3500"))

raw_ca = os.getenv("CHAT_CA_CERT")
if raw_ca:
    ca_path = Path(raw_ca)
    CA_CERT_FILE = str(ca_path if ca_path.is_absolute() else (BASE_DIR / ca_path))
else:
    CA_CERT_FILE = None

#print("HOST:", HOST, "PORT:", PORT, "CA_CERT_FILE:", CA_CERT_FILE, "EXISTS:", Path(CA_CERT_FILE).exists() if CA_CERT_FILE else False)

def create_tls_socket(host: str, port: int, ca_cert_file: str | None = None) -> ssl.SSLSocket:
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca_cert_file)
    context.minimum_version = ssl.TLSVersion.TLSv1_2

    raw_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    raw_socket.settimeout(10)

    try:
        raw_socket.connect((host, port))
        tls_socket = context.wrap_socket(raw_socket, server_hostname=host)
        tls_socket.settimeout(None)
        return tls_socket
    except Exception:
        raw_socket.close()
        raise

client_socket = create_tls_socket(HOST, PORT, CA_CERT_FILE)
joined = False
online_users = set()
join_response = threading.Event()
message_response = threading.Event()
exit_response = threading.Event()

def receive_messages():
    while True:
        try:
            message = client_socket.recv(1024)
            if not message:
                print("Disconnected from server.")
                break

            decoded = message.decode("utf-8")
            for line in decoded.splitlines():
                if line.strip():
                    handle_status_code(line.strip())
        except Exception as e:
            print("Connection lost: ", e)
            break


def handle_status_code(message: str):
    global joined
    if message.startswith("100"):
        print("You are logged into the chatroom!")
        joined = True
        join_response.set()
        
    elif message.startswith("JOINED"):
        username = message.removeprefix("JOINED ")
        online_users.add(username)
        print(f"\n{username} joined the chatroom.")

    elif message.startswith("101"):
        print("There is already someone in the chatroom with that username!")
        joined = False
        join_response.set()

    elif message.startswith("102"):
        print("Your username is too long! It is a maximum of 16 characters")
        joined = False
        join_response.set()

    elif message.startswith("103"):
        print("Your username contains an invalid charecter! Usernames can only contain a-z, A-Z and/or 0-9")
        joined = False
        join_response.set()

    elif message.startswith("104"):
        print("You have not entered a username")
        joined = False
        join_response.set()

        
    elif message.startswith("LEFT"):
        username = message.removeprefix("LEFT ")
        online_users.remove(username)
        print(f"\n{username} left the chatroom.")
        #print(f"Current users: {online_users}")

    elif message.startswith("PRIVATE"):
        print(f"\n{message}")

    elif message.startswith("PUBLIC"):
        print(f"\n{message}")

    elif message.startswith("200"):
        print("you left the chatroom")
        exit_response.set()
        
    elif message.startswith("300") or message.startswith("400"):
        print("Your message was sent successfully")
        message_response.set()
    elif message.startswith("301") or message.startswith("402"):
        print("The message you entered was too long")
        message_response.set()
    elif message.startswith("401"):
        print("The reciver username you entered cannot be found!")
        message_response.set()
    elif message.startswith("403"):
        print("The recipient username you entered is invalid")
        message_response.set()
    elif message.startswith("500"):
        print("an error has occured")
        
receiver_thread = threading.Thread(
    target=receive_messages,
    daemon=True
)

receiver_thread.start()

if __name__ == "__main__":
    print("\nChat Room Login")
    while not joined:
        username = input("Enter your username to join chatroom: ")

        protocol_message = f"JOIN {username}\n"
        join_response.clear()
        client_socket.sendall(
            protocol_message.encode("utf-8")
        )

        join_response.wait()
        
    while joined:
        print("\n ~Chatroom Menu~ \n1. Send a public message\n2. Send a private message\n3. Leave the chatroom")
        choice = input("\nEnter the number corresponding to the action you want to do: ")

        if choice == "1":
            message = input("Enter message: ")
            protocol_message = f"PUBLIC {message}\n"
            message_response.clear()
            client_socket.sendall(
                protocol_message.encode("utf-8")
            )
            message_response.wait()
        elif choice == "2":
            reciver = input("Who do you want to send a message to? ")
            message = input("Enter message: ")
            protocol_message = f"PRIVATE {reciver} {message}\n"
            message_response.clear()
            client_socket.sendall(
                protocol_message.encode("utf-8")
            )
            message_response.wait()
        elif choice == "3":
            print("You logged out of the chatroom")
            client_socket.sendall(
                b"EXIT\n"
            )
            exit_response.wait()
            break
        else:
            print("That was an invalid choice. Please enter 1, 2, or 3")
    client_socket.close()