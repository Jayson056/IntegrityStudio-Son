import os
import sys
import http.server
import socketserver
import webbrowser
from threading import Timer

# Set Port and Directory path
PORT = int(os.environ.get('PORT', 8080))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DIRECTORY = os.path.join(SCRIPT_DIR, 'WEBAPP', 'dist')

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # Serve the built web application files from the WEBAPP/dist directory
        super().__init__(*args, directory=DIRECTORY, **kwargs)
        
    def log_message(self, format, *args):
        # Override to suppress standard HTTP request logs for a cleaner terminal
        pass

def launch_browser():
    print(f"\n[IntegrityStudio] Launching browser to http://localhost:{PORT}...")
    webbrowser.open(f"http://localhost:{PORT}")

if __name__ == "__main__":
    # Ensure build directory exists
    if not os.path.exists(DIRECTORY) or not os.path.exists(os.path.join(DIRECTORY, 'index.html')):
        print("=" * 65)
        print(f"Error: Build files not found at {DIRECTORY}")
        print("Please compile the web app first by running standard Vite builds,")
        print("or ensure npm run build was successful.")
        print("=" * 65)
        sys.exit(1)

    print("=" * 65)
    print("        [INTEGRITYSTUDIO LOCAL VERIFICATION AGENT]")
    print("=" * 65)
    print(f"Serving Production Files from: {DIRECTORY}")
    print(f"Local Server Port            : {PORT}")
    print(f"Target URL                   : http://localhost:{PORT}")
    print("=" * 65)
    print("-> Press Ctrl+C at any time to terminate the local server session.")
    
    # Wait 1.0 second for socket establishment before opening the browser
    Timer(1.0, launch_browser).start()
    
    # Configure TCPServer socket address reuse and start the listener loop
    socketserver.TCPServer.allow_reuse_address = True
    try:
        with socketserver.TCPServer(("", PORT), CustomHandler) as httpd:
            httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[IntegrityStudio] Shutting down verification server. Goodbye!")
        sys.exit(0)
    except Exception as e:
        print(f"\n[IntegrityStudio] Server error occurred: {e}")
        sys.exit(1)
