import json
import os
from pathlib import Path
from typing import Dict, List, Tuple

import streamlit as st

APP_TITLE = "Starfield Inventory Planner"
DATA_DIR = Path("data")
INVENTORY_FILE = DATA_DIR / "inventory.json"
BLUEPRINTS_FILE = DATA_DIR / "blueprints.json"
ITEMS_FILE = DATA_DIR / "items.json"


DEFAULT_BLUEPRINTS = [
    {
        "name": "Weapon Mod: Stabilizing Stock",
        "requirements": {
            "Adhesive": 2,
            "Aluminum": 3,
            "Polymer": 1
        },
        "notes": "Example blueprint. Replace with your own from your game."
    },
    {
        "name": "Outpost: Power Generator (Basic)",
        "requirements": {
            "Aluminum": 5,
            "Iron": 4,
            "Tungsten": 2
        },
        "notes": "Example only; adjust to actual in-game recipe you use."
    }
]

# ---------------------------
# Persistence helpers
# ---------------------------

def ensure_data_files():
    DATA_DIR.mkdir(exist_ok=True)
    if not ITEMS_FILE.exists():
        ITEMS_FILE.write_text(json.dumps(DEFAULT_ITEMS, indent=2))
    if not INVENTORY_FILE.exists():
        INVENTORY_FILE.write_text(json.dumps({}, indent=2))
    if not BLUEPRINTS_FILE.exists():
        BLUEPRINTS_FILE.write_text(json.dumps(DEFAULT_BLUEPRINTS, indent=2))


def load_json(path: Path):
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def save_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2))


# ---------------------------
# Domain helpers
# ---------------------------

def compute_missing(inventory: Dict[str, int], requirements: Dict[str, int]) -> Tuple[Dict[str, int], Dict[str, int]]:
    """Return (have_dict, need_dict) given inventory and requirements."""
    have = {}
    need = {}
    for item, req_qty in requirements.items():
        owned = int(inventory.get(item, 0))
        have[item] = min(owned, req_qty)
        short = req_qty - owned
        if short > 0:
            need[item] = short
    return have, need


def total_weight(items_list: List[Dict], quantities: Dict[str, int]) -> float:
    weights = {i["name"]: i.get("weight", 0.0) for i in items_list}
    return sum(weights.get(name, 0.0) * qty for name, qty in quantities.items())


# ---------------------------
# UI: Sections
# ---------------------------

def inventory_section(items: List[Dict], inventory: Dict[str, int]):
    st.subheader("Inventory")
    st.caption("Log what you currently own across ship, outposts, and storage.")

    # Add/update inventory
    with st.form("add_inv_form", clear_on_submit=False):
        item_names = [i["name"] for i in items]
        col1, col2, col3 = st.columns([4, 2, 1])
        with col1:
            inv_item = st.selectbox("Item", item_names)
        with col2:
            inv_qty = st.number_input("Quantity", min_value=0, step=1, value=0)
        submitted = st.form_submit_button("Add / Update")
    if submitted:
        inventory[inv_item] = int(inv_qty)
        save_json(INVENTORY_FILE, inventory)
        st.success(f"Saved {inv_item} → {inv_qty}")

    # Inventory table
    if inventory:
        st.markdown("### Current Inventory")
        st.dataframe({"Item": list(inventory.keys()), "Qty": list(inventory.values())})
        # Weight summary
        inv_weight = total_weight(items, inventory)
        st.caption(f"Estimated total weight: {inv_weight:.1f}")
    else:
        st.info("No inventory yet. Use the form above to add items.")

    # Clear inventory
    if st.button("Clear Inventory"):
        inventory.clear()
        save_json(INVENTORY_FILE, inventory)
        st.warning("Inventory cleared.")


def blueprints_section(items: List[Dict], blueprints: List[Dict]):
    st.subheader("Blueprints (Build Recipes)")
    st.caption("Store recipes for mods, ship parts, research, outpost structures, etc.")

    # Add a new blueprint
    with st.expander("Add New Blueprint"):
        with st.form("add_bp_form"):
            name = st.text_input("Blueprint Name")
            note = st.text_area("Notes (optional)")
            st.markdown("**Requirements**")
            item_names = [i["name"] for i in items]
            reqs: Dict[str, int] = {}
            # dynamic requirement rows
            rows = st.number_input("Number of different items in this recipe", min_value=1, max_value=20, value=3)
            for idx in range(int(rows)):
                c1, c2 = st.columns([3, 1])
                with c1:
                    it = st.selectbox(f"Item #{idx+1}", item_names, key=f"bp_item_{idx}")
                with c2:
                    qty = st.number_input(f"Qty #{idx+1}", min_value=0, step=1, value=1, key=f"bp_qty_{idx}")
                if qty > 0:
                    reqs[it] = int(qty)
            submitted = st.form_submit_button("Add Blueprint")
        if submitted and name.strip():
            blueprints.append({"name": name.strip(), "requirements": reqs, "notes": note.strip()})
            save_json(BLUEPRINTS_FILE, blueprints)
            st.success(f"Added blueprint: {name}")

    # Show table of blueprints
    if blueprints:
        st.markdown("### Saved Blueprints")
        for i, bp in enumerate(blueprints):
            with st.expander(f"{bp['name']}"):
                st.write("**Requirements:**")
                st.table({"Item": list(bp["requirements"].keys()), "Qty": list(bp["requirements"].values())})
                if bp.get("notes"):
                    st.caption(bp["notes"])
                cols = st.columns(3)
                if cols[0].button("Delete", key=f"del_{i}"):
                    blueprints.pop(i)
                    save_json(BLUEPRINTS_FILE, blueprints)
                    st.warning("Blueprint deleted.")
                    st.experimental_rerun()
    else:
        st.info("No blueprints yet. Add one above.")


def planner_section(items: List[Dict], inventory: Dict[str, int], blueprints: List[Dict]):
    st.subheader("Planner")
    st.caption("Pick a blueprint (or multiple) and see what you can build vs. what you're missing.")

    if not blueprints:
        st.info("Add at least one blueprint to use the planner.")
        return

    bp_names = [bp["name"] for bp in blueprints]
    selection = st.multiselect("Choose blueprints to build", bp_names)

    # Aggregate requirements
    combined_reqs: Dict[str, int] = {}
    chosen = [bp for bp in blueprints if bp["name"] in selection]
    for bp in chosen:
        for item, qty in bp["requirements"].items():
            combined_reqs[item] = combined_reqs.get(item, 0) + int(qty)

    if not combined_reqs:
        st.info("Select one or more blueprints.")
        return

    have, need = compute_missing(inventory, combined_reqs)

    st.markdown("### Summary")
    col1, col2 = st.columns(2)
    with col1:
        st.write("**Owned (counts toward build)**")
        st.table({"Item": list(have.keys()), "Qty Used": list(have.values())})
        st.caption(f"Weight of owned used: {total_weight(items, have):.1f}")
    with col2:
        st.write("**Still Needed**")
        st.table({"Item": list(need.keys()), "Qty Needed": list(need.values())})
        st.caption(f"Weight to acquire: {total_weight(items, need):.1f}")

    # Export a shopping list
    if st.button("Export shopping list (JSON)"):
        out = {"selected_blueprints": selection, "need": need}
        out_path = DATA_DIR / "shopping_list.json"
        save_json(out_path, out)
        st.success(f"Saved shopping_list.json → {out_path.resolve()}")



def items_section(items: List[Dict]):
    st.subheader("Items Database")
    st.caption("Lightweight list of items/resources with optional weight. Extend as needed.")

    st.markdown("### Add Item")
    with st.form("add_item_form"):
        name = st.text_input("Item name")
        typ = st.selectbox("Type", ["Resource", "Manufactured", "Gas", "Component", "Other"])
        weight = st.number_input("Weight (optional)", min_value=0.0, step=0.1, value=0.0)
        submitted = st.form_submit_button("Add Item")
    if submitted and name.strip():
        # prevent duplicates by name
        names = {i["name"].lower() for i in items}
        if name.strip().lower() in names:
            st.error("Item already exists.")
        else:
            items.append({"name": name.strip(), "type": typ, "weight": float(weight)})
            save_json(ITEMS_FILE, items)
            st.success(f"Added item: {name}")

    if items:
        st.markdown("### Items")
        st.dataframe(items)
        if st.button("Reset to starter items"):
            save_json(ITEMS_FILE, DEFAULT_ITEMS)
            st.warning("Items reset to starter list.")
            st.experimental_rerun()


# ---------------------------
# App entry
# ---------------------------

def main():
    st.set_page_config(page_title=APP_TITLE, page_icon="🛰️", layout="wide")
    st.title(APP_TITLE)
    st.caption("Track what you own, plan builds, and auto-generate shopping lists.")

    ensure_data_files()
    items = load_json(ITEMS_FILE) or []
    inventory = load_json(INVENTORY_FILE) or {}
    blueprints = load_json(BLUEPRINTS_FILE) or []

    with st.sidebar:
        st.header("Navigation")
        page = st.radio("Go to", ["Planner", "Inventory", "Blueprints", "Items"], index=0)
        st.markdown("---")
        st.markdown("**Data Folder:** `data/` (JSON files you can back up or edit)")
        if st.button("Backup data → data/backup.json"):
            backup = {
                "items": items,
                "inventory": inventory,
                "blueprints": blueprints,
            }
            save_json(DATA_DIR / "backup.json", backup)
            st.success("Backup saved.")

    if page == "Inventory":
        inventory_section(items, inventory)
    elif page == "Blueprints":
        blueprints_section(items, blueprints)
    elif page == "Items":
        items_section(items)
    else:
        planner_section(items, inventory, blueprints)


if __name__ == "__main__":
    main()
