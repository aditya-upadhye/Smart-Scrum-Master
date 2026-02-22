#!/usr/bin/env python3
"""
Development server script that runs both Angular dev server and FastAPI backend.
"""
import subprocess
import sys
import os
import signal
import time
from pathlib import Path

# Set UTF-8 encoding for Windows console
if sys.platform == "win32":
    import codecs
    sys.stdout = codecs.getwriter("utf-8")(sys.stdout.detach())
    sys.stderr = codecs.getwriter("utf-8")(sys.stderr.detach())

# Colors for terminal output
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

def print_colored(message, color=Colors.OKGREEN):
    """Print colored message to terminal"""
    try:
        print(f"{color}{message}{Colors.ENDC}")
    except UnicodeEncodeError:
        # Fallback: remove emojis and special characters
        import re
        clean_message = re.sub(r'[^\x00-\x7F]+', '', message)
        print(f"{color}{clean_message}{Colors.ENDC}")

def check_npm_installed():
    """Check if npm is installed and accessible"""
    # On Windows, use npm.cmd to avoid PowerShell execution policy issues
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    try:
        result = subprocess.run(
            [npm_cmd, "--version"],
            capture_output=True,
            text=True,
            check=True,
            shell=False  # Don't use shell to avoid PowerShell issues
        )
        return npm_cmd, result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        # Try alternative on Windows
        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    ["npm", "--version"],
                    capture_output=True,
                    text=True,
                    check=True,
                    shell=True
                )
                return "npm", result.stdout.strip()
            except:
                pass
        return None, None

def run_dev_servers():
    """Run both Angular and FastAPI servers concurrently"""
    
    # Get project root directory
    project_root = Path(__file__).parent.parent
    angular_dir = project_root / "src" / "smart_scrum_master" / "frontend" / "smart-scrum-ui"
    
    print_colored("\n" + "="*60, Colors.HEADER)
    print_colored("  Smart Scrum Master - Development Mode", Colors.HEADER)
    print_colored("="*60 + "\n", Colors.HEADER)
    
    # Check if npm is installed
    npm_cmd, npm_version = check_npm_installed()
    if not npm_cmd:
        print_colored("[ERROR] npm is not installed or not in PATH", Colors.FAIL)
        print_colored("\nPlease install Node.js and npm:", Colors.WARNING)
        print_colored("  - Download from: https://nodejs.org/", Colors.OKBLUE)
        print_colored("  - Or use a package manager:", Colors.OKBLUE)
        print_colored("    * Windows: choco install nodejs", Colors.OKBLUE)
        print_colored("    * Mac: brew install node", Colors.OKBLUE)
        print_colored("    * Linux: sudo apt install nodejs npm\n", Colors.OKBLUE)
        sys.exit(1)
    
    print_colored(f"[OK] npm version {npm_version} found\n", Colors.OKGREEN)
    
    # Check if Angular directory exists
    if not angular_dir.exists():
        print_colored(f"[ERROR] Angular directory not found: {angular_dir}", Colors.FAIL)
        sys.exit(1)
    
    # Check if node_modules exists
    node_modules = angular_dir / "node_modules"
    if not node_modules.exists():
        print_colored("[INSTALL] Installing Angular dependencies...", Colors.WARNING)
        try:
            if sys.platform == "win32":
                # Use shell=True on Windows to avoid PowerShell issues
                subprocess.run(
                    f'cd /d "{angular_dir}" && npm install',
                    check=True,
                    shell=True
                )
            else:
                subprocess.run(
                    [npm_cmd, "install"],
                    cwd=angular_dir,
                    check=True
                )
            print_colored("[OK] Angular dependencies installed\n", Colors.OKGREEN)
        except subprocess.CalledProcessError as e:
            print_colored(f"[ERROR] Failed to install Angular dependencies: {e}", Colors.FAIL)
            sys.exit(1)
    
    processes = []
    
    try:
        # Start Angular dev server
        print_colored("[START] Starting Angular dev server on http://localhost:4200", Colors.OKCYAN)
        
        # On Windows, we need to use shell=True or call npm.cmd directly
        if sys.platform == "win32":
            # Use cmd.exe to run npm start
            angular_process = subprocess.Popen(
                f'cd /d "{angular_dir}" && npm start',
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                bufsize=1,
                shell=True
            )
        else:
            angular_process = subprocess.Popen(
                [npm_cmd, "start"],
                cwd=angular_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                bufsize=1
            )
        processes.append(("Angular", angular_process))
        
        # Give Angular a moment to start
        time.sleep(2)
        
        # Start FastAPI server
        print_colored("[START] Starting FastAPI server on http://localhost:8000", Colors.OKCYAN)
        print_colored("[INFO] API docs available at http://localhost:8000/docs\n", Colors.OKBLUE)
        
        fastapi_process = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn",
                "src.smart_scrum_master.main:app",
                "--reload",
                "--host", "0.0.0.0",
                "--port", "8000"
            ],
            cwd=project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1
        )
        processes.append(("FastAPI", fastapi_process))
        
        print_colored("="*60, Colors.OKGREEN)
        print_colored("  [OK] Both servers are running!", Colors.OKGREEN)
        print_colored("="*60, Colors.OKGREEN)
        print_colored("\n[INFO] Access the application:", Colors.HEADER)
        print_colored("   - Frontend (with hot reload): http://localhost:4200", Colors.OKBLUE)
        print_colored("   - Backend API: http://localhost:8000", Colors.OKBLUE)
        print_colored("   - API Documentation: http://localhost:8000/docs", Colors.OKBLUE)
        print_colored("\n[WARNING] Press Ctrl+C to stop both servers\n", Colors.WARNING)
        
        # Monitor both processes and print their output
        while True:
            for name, process in processes:
                if process.poll() is not None:
                    print_colored(f"\n[ERROR] {name} server stopped unexpectedly", Colors.FAIL)
                    raise KeyboardInterrupt
                
                # Read and print output
                try:
                    line = process.stdout.readline()
                    if line:
                        prefix = f"[{name}] "
                        color = Colors.OKCYAN if name == "Angular" else Colors.OKGREEN
                        print(f"{color}{prefix}{Colors.ENDC}{line.rstrip()}")
                except:
                    pass
            
            time.sleep(0.1)
    
    except KeyboardInterrupt:
        print_colored("\n\n[STOP] Shutting down servers...", Colors.WARNING)
        
        # Terminate all processes
        for name, process in processes:
            try:
                print_colored(f"   Stopping {name} server...", Colors.WARNING)
                process.terminate()
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                print_colored(f"   Force killing {name} server...", Colors.FAIL)
                process.kill()
            except Exception as e:
                print_colored(f"   Error stopping {name}: {e}", Colors.FAIL)
        
        print_colored("\n[OK] All servers stopped. Goodbye!\n", Colors.OKGREEN)
        sys.exit(0)
    
    except Exception as e:
        print_colored(f"\n[ERROR] Error: {e}", Colors.FAIL)
        
        # Clean up processes
        for name, process in processes:
            try:
                process.terminate()
                process.wait(timeout=5)
            except:
                process.kill()
        
        sys.exit(1)

if __name__ == "__main__":
    run_dev_servers()
