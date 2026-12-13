"""
Modern Icon Generator for AgriStore (المخزن)
Generates crisp, high-resolution vector SVGs matching the modern target UI:
- Modern 3D isometric cubes
- Clean flat & gradient business iconography
- Semantic colors matching the palette (Blue #1685E5, Orange #FFB020, Green #20B96B, Red #E94B5A, Purple #8B5CF6, Teal #0EA5A8)
"""
from __future__ import annotations
import os

ICONS = {
    # 1. Title bar 3x3 grid dots launcher
    "grid_dots": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <rect x="3" y="3" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="10" y="3" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="17" y="3" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="3" y="10" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="10" y="10" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="17" y="10" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="3" y="17" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="10" y="17" width="4" height="4" rx="1" fill="#FFFFFF"/>
        <rect x="17" y="17" width="4" height="4" rx="1" fill="#FFFFFF"/>
    </svg>""",

    # 2. Modern 3D isometric cube (App Icon & Products)
    "app_cube": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <!-- Isometric 3D Box with Vibrant Orange/Yellow Top, Blue/Red Faces -->
        <polygon points="24,4 44,15 24,26 4,15" fill="#FFB020"/>
        <polygon points="24,4 34,9.5 24,15 14,9.5" fill="#FFD166" opacity="0.6"/>
        <polygon points="4,15 24,26 24,45 4,34" fill="#E94B5A"/>
        <polygon points="44,15 24,26 24,45 44,34" fill="#1685E5"/>
    </svg>""",

    # 3. Products (Bright Blue 3D isometric cube)
    "products": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <polygon points="24,4 44,15 24,26 4,15" fill="#60A5FA"/>
        <polygon points="24,4 34,9.5 24,15 14,9.5" fill="#93C5FD" opacity="0.7"/>
        <polygon points="4,15 24,26 24,44 4,33" fill="#2563EB"/>
        <polygon points="44,15 24,26 24,44 44,33" fill="#1D4ED8"/>
    </svg>""",

    # 4. Inventory (Coral / Red 3D warehouse box)
    "inventory": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <polygon points="24,4 44,15 24,26 4,15" fill="#F87171"/>
        <polygon points="24,4 34,9.5 24,15 14,9.5" fill="#FCA5A5" opacity="0.6"/>
        <polygon points="4,15 24,26 24,44 4,33" fill="#DC2626"/>
        <polygon points="44,15 24,26 24,44 44,33" fill="#B91C1C"/>
    </svg>""",

    # 5. Customers (Teal / Green modern group of people)
    "customers": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <circle cx="24" cy="14" r="7" fill="#0EA5A8"/>
        <path d="M11 38 C11 29 17 26 24 26 C31 26 37 29 37 38 Z" fill="#0EA5A8"/>
        <circle cx="11" cy="18" r="5" fill="#20B96B" opacity="0.85"/>
        <path d="M3 40 C3 33 8 30 14 30 C15.5 30 17 30.5 18.2 31.2 C16.2 33 15 35.8 15 39 L15 40 Z" fill="#20B96B" opacity="0.85"/>
        <circle cx="37" cy="18" r="5" fill="#20B96B" opacity="0.85"/>
        <path d="M45 40 C45 33 40 30 34 30 C32.5 30 31 30.5 29.8 31.2 C31.8 33 33 35.8 33 39 L33 40 Z" fill="#20B96B" opacity="0.85"/>
    </svg>""",

    # 6. Suppliers (Orange modern delivery truck)
    "suppliers": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="4" y="14" width="26" height="20" rx="3" fill="#FFB020"/>
        <path d="M30 19 L38 19 L44 26 L44 34 L30 34 Z" fill="#F59E0B"/>
        <rect x="33" y="21" width="6" height="6" rx="1" fill="#FEF3C7"/>
        <circle cx="13" cy="36" r="4.5" fill="#334155"/>
        <circle cx="13" cy="36" r="2" fill="#FFFFFF"/>
        <circle cx="37" cy="36" r="4.5" fill="#334155"/>
        <circle cx="37" cy="36" r="2" fill="#FFFFFF"/>
        <path d="M12 21 L18 21 M10 25 L20 25" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>
    </svg>""",

    # 7. Invoices (Purple clipboard / invoice with checkmark)
    "invoices": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="8" y="8" width="32" height="36" rx="5" fill="#8B5CF6"/>
        <rect x="12" y="14" width="24" height="26" rx="3" fill="#FFFFFF"/>
        <rect x="17" y="4" width="14" height="6" rx="2" fill="#7C3AED"/>
        <line x1="16" y1="20" x2="28" y2="20" stroke="#8B5CF6" stroke-width="2.5" stroke-linecap="round"/>
        <line x1="16" y1="26" x2="26" y2="26" stroke="#94A3B8" stroke-width="2" stroke-linecap="round"/>
        <line x1="16" y1="32" x2="22" y2="32" stroke="#94A3B8" stroke-width="2" stroke-linecap="round"/>
    </svg>""",

    # 8. Sales / Movements (Two-way opposing arrows: Orange/Yellow)
    "sales": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M10 18 L34 18 M26 10 L34 18 L26 26" stroke="#FFB020" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M38 30 L14 30 M22 22 L14 30 L22 38" stroke="#F59E0B" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>""",

    # 9. Expenses (Red money sack with white coin)
    "expenses": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M24 6 C20 6 18 10 17 13 L31 13 C30 10 28 6 24 6 Z" fill="#E94B5A"/>
        <rect x="16" y="13" width="16" height="3" rx="1.5" fill="#DC2626"/>
        <path d="M16 16 C10 18 6 25 6 33 C6 41 13 44 24 44 C35 44 42 41 42 33 C42 25 38 18 32 16 Z" fill="#E94B5A"/>
        <circle cx="24" cy="30" r="7" fill="#FFFFFF"/>
        <text x="24" y="34" font-size="11" font-family="Arial" font-weight="bold" fill="#E94B5A" text-anchor="middle">$</text>
    </svg>""",

    # 10. Tools (Blue open wrench)
    "tools": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M36 6 C31 4 25 6 22 10 L32 20 C36 17 38 11 36 6 Z" fill="#1685E5"/>
        <rect x="12" y="24" width="7" height="20" rx="3.5" transform="rotate(-45 15.5 34)" fill="#1685E5"/>
        <path d="M12 9 C8 9 5 12 5 16 C5 19 7 21 9 22 L31 44 C33 46 36 46 38 44 C40 42 40 39 38 37 L16 15 C17 13 15 9 12 9 Z" fill="#0D6EFD"/>
    </svg>""",

    # 11. Reports (Orange ascending bar chart)
    "reports": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="8" y="28" width="7" height="14" rx="2" fill="#FBBF24"/>
        <rect x="20" y="18" width="7" height="24" rx="2" fill="#F59E0B"/>
        <rect x="32" y="8" width="7" height="34" rx="2" fill="#D97706"/>
    </svg>""",

    # 12. Settings (Blue gear)
    "settings": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <circle cx="24" cy="24" r="6" fill="#FFFFFF"/>
        <path d="M24 4 L28 4 L29 9 L34 11 L38 8 L41 11 L38 16 L40 20 L45 21 L45 25 L40 26 L38 31 L41 35 L38 38 L34 35 L29 37 L28 42 L24 42 L23 37 L18 35 L14 38 L11 35 L14 31 L12 26 L7 25 L7 21 L12 20 L14 16 L11 11 L14 8 L18 11 L23 9 Z" fill="#1685E5"/>
        <circle cx="24" cy="24" r="6" fill="#F2F6FC"/>
    </svg>""",

    # 13. Backup (Blue database cylinder / storage)
    "backup": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <ellipse cx="24" cy="12" rx="16" ry="6" fill="#60A5FA"/>
        <path d="M8 12 L8 22 C8 25.3 15.2 28 24 28 C32.8 28 40 25.3 40 22 L40 12 Z" fill="#3B82F6"/>
        <ellipse cx="24" cy="22" rx="16" ry="6" fill="#60A5FA" opacity="0.4"/>
        <path d="M8 22 L8 32 C8 35.3 15.2 38 24 38 C32.8 38 40 35.3 40 32 L40 22 Z" fill="#1D4ED8"/>
    </svg>""",

    # 14. Restore (Green circular reload arrows)
    "restore": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M24 8 A16 16 0 0 1 40 24 L34 24 A10 10 0 0 0 24 14 L24 19 L15 11 L24 3 Z" fill="#20B96B"/>
        <path d="M24 40 A16 16 0 0 1 8 24 L14 24 A10 10 0 0 0 24 34 L24 29 L33 37 L24 45 Z" fill="#10B981"/>
    </svg>""",

    # 15. Logout (Red door / exit icon)
    "logout": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M20 8 L10 8 C8 8 6 10 6 12 L6 36 C6 38 8 40 10 40 L20 40" fill="none" stroke="#E94B5A" stroke-width="4.5" stroke-linecap="round"/>
        <path d="M28 16 L38 24 L28 32 M38 24 L16 24" fill="none" stroke="#E94B5A" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>""",

    # 16. Home (Sidebar header house icon)
    "home": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <polygon points="24,4 42,19 38,20 38,40 10,40 10,20 6,19" fill="#1685E5"/>
        <polygon points="24,4 44,20 38,21 24,9 10,21 4,20" fill="#FFB020"/>
        <rect x="18" y="24" width="12" height="16" rx="2" fill="#FFFFFF"/>
    </svg>""",

    # 17. Dashboard (Gauge / colorful board)
    "dashboard": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="4" y="4" width="18" height="18" rx="4" fill="#3B82F6"/>
        <rect x="26" y="4" width="18" height="24" rx="4" fill="#10B981"/>
        <rect x="4" y="26" width="18" height="18" rx="4" fill="#F59E0B"/>
        <rect x="26" y="32" width="18" height="12" rx="4" fill="#8B5CF6"/>
    </svg>""",

    # 18. Low Stock (Yellow / orange warning triangle)
    "low_stock": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <polygon points="24,5 45,41 3,41" fill="#FFB020" stroke="#F59E0B" stroke-width="2" stroke-linejoin="round"/>
        <rect x="22" y="18" width="4" height="12" rx="2" fill="#FFFFFF"/>
        <circle cx="24" cy="34" r="2.5" fill="#FFFFFF"/>
    </svg>""",

    # 19. Movements (Green / teal opposing arrows)
    "movements": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M10 18 L34 18 M26 10 L34 18 L26 26" stroke="#20B96B" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M38 30 L14 30 M22 22 L14 30 L22 38" stroke="#0EA5A8" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>""",

    # 20. Chevron right / left for navigation
    "chevron_right": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M9 5 L16 12 L9 19" fill="none" stroke="#94A3B8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>""",

    # 21. Stock Database / Value (Green database stack)
    "inventory_val": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <ellipse cx="24" cy="12" rx="16" ry="6" fill="#34D399"/>
        <path d="M8 12 L8 22 C8 25.3 15.2 28 24 28 C32.8 28 40 25.3 40 22 L40 12 Z" fill="#10B981"/>
        <ellipse cx="24" cy="22" rx="16" ry="6" fill="#34D399" opacity="0.4"/>
        <path d="M8 22 L8 32 C8 35.3 15.2 38 24 38 C32.8 38 40 35.3 40 32 L40 22 Z" fill="#059669"/>
    </svg>""",

    # Action bar SVGs
    "add_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="12" cy="12" r="9.5" fill="none" stroke="#FFFFFF" stroke-width="2"/>
        <line x1="12" y1="7" x2="12" y2="17" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round"/>
        <line x1="7" y1="12" x2="17" y2="12" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round"/>
    </svg>""",

    "edit_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04c.39-.39.39-1.02 0-1.41l-2.34-2.34c-.39-.39-1.02-.39-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z" fill="#FFFFFF"/>
    </svg>""",

    "delete_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z" fill="#FFFFFF"/>
    </svg>""",

    "print_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M19 8H5c-1.66 0-3 1.34-3 3v6h4v4h12v-4h4v-6c0-1.66-1.34-3-3-3zm-3 11H8v-5h8v5zm3-7c-.55 0-1-.45-1-1s.45-1 1-1 1 .45 1 1-.45 1-1 1zm-1-9H6v4h12V3z" fill="#FFFFFF"/>
    </svg>""",

    "cart_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="9" cy="20" r="2" fill="#FFFFFF"/>
        <circle cx="18" cy="20" r="2" fill="#FFFFFF"/>
        <path d="M1 2h3l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L22 6H6" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>""",

    "close_white": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <line x1="5" y1="5" x2="19" y2="19" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>
        <line x1="19" y1="5" x2="5" y2="19" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>
    </svg>""",

    "refresh_blue": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z" fill="#FFFFFF"/>
    </svg>""",

    "excel": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
        <rect x="2" y="2" width="28" height="28" rx="4" fill="#20B96B"/>
        <text x="16" y="22" font-size="16" font-family="Arial" font-weight="bold" fill="#FFFFFF" text-anchor="middle">X</text>
    </svg>""",

    "pdf": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
        <rect x="2" y="2" width="28" height="28" rx="4" fill="#E94B5A"/>
        <text x="16" y="21" font-size="11" font-family="Arial" font-weight="bold" fill="#FFFFFF" text-anchor="middle">PDF</text>
    </svg>""",

    "printer_blue": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M19 8H5c-1.66 0-3 1.34-3 3v6h4v4h12v-4h4v-6c0-1.66-1.34-3-3-3zm-3 11H8v-5h8v5zm3-7c-.55 0-1-.45-1-1s.45-1 1-1 1 .45 1 1-.45 1-1 1zm-1-9H6v4h12V3z" fill="#1685E5"/>
    </svg>""",

    "search": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="10" cy="10" r="7" fill="none" stroke="#65758B" stroke-width="2.5"/>
        <line x1="15" y1="15" x2="21" y2="21" stroke="#65758B" stroke-width="2.5" stroke-linecap="round"/>
    </svg>""",

    "purchases": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="6" y="12" width="26" height="22" rx="3" fill="#3B82F6"/>
        <path d="M32 18 L40 18 L44 25 L44 34 L32 34 Z" fill="#2563EB"/>
        <circle cx="15" cy="38" r="4" fill="#334155"/>
        <circle cx="37" cy="38" r="4" fill="#334155"/>
        <path d="M19 18 L19 28 M14 23 L24 23" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>
    </svg>""",

    "units": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="8" y="22" width="14" height="16" rx="2" fill="#FFB020"/>
        <rect x="26" y="14" width="16" height="24" rx="2" fill="#60A5FA"/>
        <path d="M20 10 L28 10 M24 6 L24 14" stroke="#8B5CF6" stroke-width="3" stroke-linecap="round"/>
    </svg>""",

    "brands": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <path d="M8 8 L24 8 L42 26 L26 42 L8 24 Z" fill="#E94B5A"/>
        <circle cx="16" cy="16" r="3.5" fill="#FFFFFF"/>
    </svg>""",

    "categories": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="6" y="6" width="16" height="16" rx="3" fill="#1685E5"/>
        <rect x="26" y="6" width="16" height="16" rx="3" fill="#20B96B"/>
        <rect x="6" y="26" width="16" height="16" rx="3" fill="#FFB020"/>
        <rect x="26" y="26" width="16" height="16" rx="3" fill="#8B5CF6"/>
    </svg>""",

    "lock": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <rect x="10" y="20" width="28" height="22" rx="4" fill="#FFB020"/>
        <path d="M16 20 L16 14 C16 9.5 19.5 6 24 6 C28.5 6 32 9.5 32 14 L32 20" fill="none" stroke="#F59E0B" stroke-width="4.5" stroke-linecap="round"/>
        <circle cx="24" cy="29" r="3" fill="#FFFFFF"/>
    </svg>""",

    "permissions": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
        <circle cx="24" cy="16" r="7" fill="#0EA5A8"/>
        <path d="M12 36 C12 28 17 25 24 25 C31 25 36 28 36 36 Z" fill="#0EA5A8"/>
        <circle cx="34" cy="34" r="8" fill="#FFB020"/>
        <path d="M31 34 L33 37 L38 31" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>"""
}

def generate_icons(target_dir="d:/AgriStore/assets/icons"):
    os.makedirs(target_dir, exist_ok=True)
    for name, svg_content in ICONS.items():
        filepath = os.path.join(target_dir, f"{name}.svg")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(svg_content.strip())
    print(f"Generated {len(ICONS)} modern SVG icons in {target_dir}")

if __name__ == "__main__":
    generate_icons()
