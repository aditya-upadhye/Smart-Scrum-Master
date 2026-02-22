#!/usr/bin/env python3
"""
Build script for Angular frontend.
"""
import subprocess
import sys
from pathlib import Path

def build_frontend():
    """Build the Angular frontend"""
    
    # Get Angular directory
    project_root = Path(__file__).parent.parent
    angular_dir = project_root / "src" / "smart_scrum_master" / "frontend" / "smart-scrum-ui"
    
    print("="*60)
    print("  Building Angular Frontend")
    print("="*60)
    print()
    
    if not angular_dir.exists():
        print(f"[ERROR] Angular directory not found: {angular_dir}")
        sys.exit(1)
    
    # Check if node_modules exists
    node_modules = angular_dir / "node_modules"
    if not node_modules.exists():
        print("[INSTALL] Installing Angular dependencies...")
        try:
            if sys.platform == "win32":
                subprocess.run(
                    f'cd /d "{angular_dir}" && npm install',
                    check=True,
                    shell=True
                )
            else:
                subprocess.run(
                    ["npm", "install"],
                    cwd=angular_dir,
                    check=True
                )
            print("[OK] Dependencies installed\n")
        except subprocess.CalledProcessError as e:
            print(f"[ERROR] Failed to install dependencies: {e}")
            sys.exit(1)
    
    # Build Angular app
    print("[BUILD] Building Angular application...")
    print("This may take a few minutes...\n")
    
    try:
        if sys.platform == "win32":
            result = subprocess.run(
                f'cd /d "{angular_dir}" && npm run build -- --base-href /smartscrum/',
                check=True,
                shell=True,
                capture_output=False
            )
        else:
            result = subprocess.run(
                ["npm", "run", "build", "--", "--base-href", "/smartscrum/"],
                cwd=angular_dir,
                check=True
            )
        
        print("\n" + "="*60)
        print("[OK] Build completed successfully!")
        print("="*60)
        print("\nYou can now run the application with:")
        print("  poetry run uvicorn src.smart_scrum_master.main:app --reload --host 0.0.0.0 --port 8000")
        print("\nAccess at: http://localhost:8000/smartscrum\n")
        
    except subprocess.CalledProcessError as e:
        print(f"\n[ERROR] Build failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    build_frontend()
