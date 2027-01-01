"""
jarvis_core/intent_router.py
─────────────────────────────────────────────────────────────────────────────
Smart Tool Router & System 1 / System 2 Reflex Classifier extracted from jarvis.py.
Keeps LLM tool-schema token payload minimal per turn and routes action queries
deterministically to System 2 while keeping pure greetings instant (0ms).
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

logger = logging.getLogger("JARVIS.IntentRouter")


def _get_tool_name(t: Any) -> str:
    """Safe extractor for tool name from any tool schema dictionary."""
    if not isinstance(t, dict):
        return ""
    if "function" in t and isinstance(t["function"], dict):
        return str(t["function"].get("name") or "")
    return str(t.get("name") or "")


_KEYWORD_TOOL_MAPPING: Dict[str, List[str]] = {
    # ระบบโทรศัพท์ ตรวจสอบเบอร์ และสายเรียกเข้า (Telephony & Scam Phone Verification)
    "โทร": ["call_boss"],
    "โทรหา": ["call_boss"],
    "โทรเข้า": ["call_boss", "check_scam_phone_number"],
    "โทรศัพท์": ["call_boss", "check_scam_phone_number"],
    "โทรมา": ["call_boss", "check_scam_phone_number"],
    "เบอร์": ["check_scam_phone_number", "search_web"],
    "เบอร์โทร": ["check_scam_phone_number", "search_web"],
    "มิจฉาชีพ": ["check_scam_phone_number", "search_web"],
    "สแกม": ["check_scam_phone_number", "search_web"],
    "scam": ["check_scam_phone_number", "search_web"],
    "สแปม": ["check_scam_phone_number", "search_web"],
    "spam": ["check_scam_phone_number", "search_web"],
    "หลอกลวง": ["check_scam_phone_number", "search_web"],
    "คอลเซ็นเตอร์": ["check_scam_phone_number", "search_web"],
    "ใครโทรมา": ["check_scam_phone_number", "search_web"],
    "เช็คเบอร์": ["check_scam_phone_number", "search_web"],
    "ตรวจเบอร์": ["check_scam_phone_number", "search_web"],
    "call": ["call_boss"],
    "phone": ["call_boss", "check_scam_phone_number"],

    # IoT & ระบบบ้านอัจฉริยะ (Home Assistant)
    "ไฟ": ["toggle_home_assistant_device", "control_light", "get_light_status", "get_ha_entities"],
    "หลอดไฟ": ["toggle_home_assistant_device", "control_light", "get_light_status"],
    "สวิตช์": ["toggle_home_assistant_device", "control_light", "get_light_status"],
    "แสงสว่าง": ["control_light", "get_light_status"],
    "บรรยากาศ": ["set_ambiance", "control_light"],
    "ธีมแสง": ["set_ambiance", "control_light"],
    "home assistant": ["toggle_home_assistant_device", "control_light", "get_ha_entities", "call_home_assistant_service", "activate_scene"],
    "ha": ["toggle_home_assistant_device", "control_light", "get_ha_entities", "call_home_assistant_service"],
    "entity": ["get_ha_entities"],
    "scene": ["activate_scene"],
    "ซีน": ["activate_scene"],
    "แอร์": ["set_ac_temperature", "toggle_home_assistant_device", "call_home_assistant_service"],
    "อุณหภูมิ": ["set_ac_temperature"],
    "ความเย็น": ["set_ac_temperature"],
    "ac": ["set_ac_temperature"],

    # กล้อง ระบบตรวจจับภาพ และ ROSE Native Vision HUD / Deep Product Intel
    "กล้อง": ["capture_webcam", "vision_hud_command", "deep_product_research", "analyze_tactical_face_recon"],
    "เว็บแคม": ["capture_webcam", "vision_hud_command", "deep_product_research"],
    "webcam": ["capture_webcam", "vision_hud_command", "deep_product_research"],
    "camera": ["capture_webcam", "vision_hud_command", "deep_product_research"],
    "สแกนหน้า": ["analyze_tactical_face_recon", "capture_webcam"],
    "ใบหน้า": ["analyze_tactical_face_recon"],
    "ไฮไลท์": ["vision_hud_command"],
    "highlight": ["vision_hud_command"],
    "วงวัตถุ": ["vision_hud_command"],
    "ตีกรอบ": ["vision_hud_command"],
    "กางข้อมูล": ["pull_research_wall", "deep_product_research"],
    "กางการ์ด": ["pull_research_wall", "deep_product_research"],
    "แสดงการ์ด": ["pull_research_wall", "deep_product_research"],
    "ปิดการ์ด": ["close_research_wall"],
    "เคลียร์การ์ด": ["close_research_wall"],
    "research wall": ["pull_research_wall", "close_research_wall"],
    "ค้นลึก": ["deep_product_research"],
    "รีวิวสินค้า": ["deep_product_research", "search_web"],
    "รีวิว": ["deep_product_research", "search_web"],
    "สินค้านี้": ["deep_product_research"],
    "ของชิ้นนี้": ["deep_product_research"],
    "อันนี้คืออะไร": ["deep_product_research", "vision_hud_command"],

    # หน้าจอ เมาส์ คีย์บอร์ด และ GUI Control / Skydive Hybrid Desktop Copilot
    "หน้าจอ": ["desktop_copilot", "live_video_stream", "take_screenshot", "analyze_desktop_screen_operation", "gui_get_screen_info", "analyze_hud_object"],
    "จอ": ["desktop_copilot", "take_screenshot", "gui_get_screen_info"],
    "ชี้ให้": ["desktop_copilot"],
    "ชี้ปุ่ม": ["desktop_copilot"],
    "ชี้เป้า": ["desktop_copilot"],
    "ช่วยชี้": ["desktop_copilot"],
    "อยู่ตรงไหน": ["desktop_copilot"],
    "กดตรงไหน": ["desktop_copilot"],
    "คลิกตรงไหน": ["desktop_copilot"],
    "วงให้": ["desktop_copilot"],
    "วงปุ่ม": ["desktop_copilot"],
    "วงกลมให้": ["desktop_copilot"],
    "สอนกด": ["desktop_copilot"],
    "สอนใช้": ["desktop_copilot"],
    "สอนผม": ["desktop_copilot"],
    "ล้างวง": ["desktop_copilot"],
    "show me": ["desktop_copilot"],
    "skydive": ["skydive_mode", "desktop_copilot"],
    "สกายไดฟ์": ["skydive_mode", "desktop_copilot"],
    "เปิดโหมด skydive": ["skydive_mode"],
    "ปิดโหมด skydive": ["skydive_mode"],
    "ปิดเสียง skydive": ["skydive_mode"],
    "เปิดเสียง skydive": ["skydive_mode"],
    "แคป": ["take_screenshot"],
    "แคปจอ": ["take_screenshot"],
    "screenshot": ["take_screenshot"],
    "screen": ["take_screenshot", "gui_get_screen_info"],
    "คลิก": ["gui_control", "control_computer_agent"],
    "พิมพ์": ["gui_control", "control_computer_agent"],
    "เมาส์": ["gui_control", "manage_afk_keeper"],
    "คีย์บอร์ด": ["gui_control"],
    "gui": ["gui_control", "gui_get_screen_info"],
    "afk": ["manage_afk_keeper"],
    "เอเอฟเค": ["manage_afk_keeper"],
    "เฝ้าหน้าจอ": ["manage_afk_keeper"],
    "เฝ้าจอ": ["manage_afk_keeper"],
    "กันหลุด": ["manage_afk_keeper"],
    "กันเด้ง": ["manage_afk_keeper"],
    "ไม่ให้เด้ง": ["manage_afk_keeper"],

    # การสร้างภาพ และค้นหารูป (Images)
    "รูป": ["generate_image", "search_image"],
    "ภาพ": ["generate_image", "search_image"],
    "รูปภาพ": ["generate_image", "search_image"],
    "วาด": ["generate_image"],
    "วาดรูป": ["generate_image"],
    "วาดภาพ": ["generate_image"],
    "สร้างรูป": ["generate_image"],
    "สร้างภาพ": ["generate_image"],
    "เสกรูป": ["generate_image"],
    "image": ["generate_image", "search_image"],
    "photo": ["generate_image", "search_image"],
    "picture": ["generate_image", "search_image"],
    "ค้นหารูป": ["search_image", "search_web"],
    "หารูป": ["search_image", "search_web"],
    "หาภาพ": ["search_image", "search_web"],
    "รูปคอร์ด": ["search_image", "search_web"],
    "ภาพคอร์ด": ["search_image", "search_web"],
    "ตารางคอร์ด": ["search_image", "search_web"],

    # ระบบปฏิบัติการ คอมพิวเตอร์ และประสิทธิภาพฮาร์ดแวร์
    "คอม": ["os_control", "manage_mission_log", "take_screenshot", "gui_get_screen_info", "get_system_diagnostics"],
    "คอมพิวเตอร์": ["os_control", "get_system_diagnostics"],
    "pc": ["os_control", "get_system_diagnostics"],
    "process": ["os_control", "manage_windows_processes"],
    "สเปก": ["get_system_diagnostics"],
    "สเปค": ["get_system_diagnostics"],
    "ซีพียู": ["get_system_diagnostics"],
    "cpu": ["get_system_diagnostics"],
    "แรม": ["get_system_diagnostics"],
    "ram": ["get_system_diagnostics"],
    "การ์ดจอ": ["get_system_diagnostics"],
    "gpu": ["get_system_diagnostics"],
    "diagnostics": ["get_system_diagnostics"],
    "ความร้อน": ["get_thermal_telemetry", "get_system_diagnostics"],
    "thermal": ["get_thermal_telemetry"],
    "heat": ["get_thermal_telemetry"],
    "แบ็กกราวนด์": ["execute_in_background"],
    "background": ["execute_in_background"],

    # จัดการไฟล์และโฟลเดอร์
    "ไฟล์": ["list_directory_contents", "move_file_or_folder"],
    "โฟลเดอร์": ["list_directory_contents", "move_file_or_folder"],
    "ไดเรกทอรี": ["list_directory_contents"],
    "file": ["list_directory_contents", "move_file_or_folder"],
    "folder": ["list_directory_contents"],
    "directory": ["list_directory_contents"],
    "ย้ายไฟล์": ["move_file_or_folder"],
    "ลบไฟล์": ["move_file_or_folder"],
    "ingest": ["ingest_local_directory", "list_directory_contents"],

    # ตัดต่อวิดีโอ วิเคราะห์วิดีโอ Native สตรีมจอสด และ CapCut
    "วิเคราะห์วิดีโอ": ["analyze_video_file"],
    "วิเคราะห์คลิป": ["analyze_video_file"],
    "ดูคลิป": ["analyze_video_file"],
    "สรุปคลิป": ["analyze_video_file"],
    "สรุปวิดีโอ": ["analyze_video_file"],
    "สตรีมจอ": ["live_video_stream"],
    "แชร์จอ": ["live_video_stream"],
    "แชร์หน้าจอ": ["live_video_stream"],
    "ดูจอสด": ["live_video_stream"],
    "ดูหน้าจอสด": ["live_video_stream"],
    "ให้ดูจอ": ["live_video_stream"],
    "สตรีมกล้อง": ["live_video_stream"],
    "หยุดสตรีม": ["live_video_stream"],
    "หยุดแชร์": ["live_video_stream"],
    "วิดีโอ": ["analyze_video_file", "auto_video_subtitle", "control_capcut"],
    "วิดีโอนี้": ["analyze_video_file", "auto_video_subtitle", "control_capcut"],
    "คลิป": ["analyze_video_file", "auto_video_subtitle", "control_capcut"],
    "คลิปนี้": ["analyze_video_file", "auto_video_subtitle", "control_capcut"],
    "ตัดต่อ": ["auto_video_subtitle", "control_capcut"],
    "ใส่ซับ": ["auto_video_subtitle", "control_capcut"],
    "ซับ": ["auto_video_subtitle", "control_capcut"],
    "ซับไตเติล": ["auto_video_subtitle", "control_capcut"],
    "auto caption": ["auto_video_subtitle", "control_capcut"],
    "caption": ["auto_video_subtitle", "control_capcut"],
    "subtitle": ["auto_video_subtitle", "control_capcut"],
    "video": ["auto_video_subtitle", "control_capcut"],
    "capcut": ["control_capcut", "auto_video_subtitle"],
    "แคปคัท": ["control_capcut", "auto_video_subtitle"],

    # การเขียนโค้ด วิเคราะห์โค้ด และสั่งรันคำสั่ง
    "โค้ด": ["run_python_code", "synaptic_code_analyzer", "write_script", "execute_command_in_terminal"],
    "สคริปต์": ["run_python_code", "write_script", "execute_command_in_terminal"],
    "ไพทอน": ["run_python_code", "execute_command_in_terminal"],
    "python": ["run_python_code", "execute_command_in_terminal"],
    "code": ["run_python_code", "synaptic_code_analyzer", "write_script", "execute_command_in_terminal"],
    "script": ["run_python_code", "write_script", "execute_command_in_terminal"],
    "terminal": ["execute_command_in_terminal"],
    "cmd": ["execute_command_in_terminal"],
    "powershell": ["execute_command_in_terminal"],
    "คลีนโค้ด": ["run_codebase_maintenance", "synaptic_code_analyzer"],
    "บำรุงรักษา": ["run_codebase_maintenance"],
    "refactor": ["run_codebase_maintenance", "synaptic_code_analyzer"],
    "payload": ["compile_and_dispatch_os_payload", "run_python_code"],

    # ค้นหาข้อมูล ท่องเว็บ และข่าวสาร
    "เว็บ": ["search_web", "browse_website"],
    "ค้นหา": ["search_web", "search_wikipedia", "browse_website", "deep_product_research"],
    "หา": ["search_web", "deep_product_research"],
    "เสิร์ช": ["search_web", "browse_website"],
    "กูเกิล": ["search_web"],
    "google": ["search_web"],
    "browse": ["browse_website", "search_web"],
    "url": ["browse_website"],
    "website": ["browse_website", "search_web"],
    "วิกิ": ["search_wikipedia", "search_web"],
    "วิกิพีเดีย": ["search_wikipedia", "search_web"],
    "wikipedia": ["search_wikipedia", "search_web"],
    "ข่าว": ["fetch_news", "search_web"],
    "news": ["fetch_news", "search_web"],
    "ราคา": ["search_web", "deep_product_research"],
    "หุ้น": ["search_web"],
    "คริปโต": ["search_web"],
    "crypto": ["search_web"],
    "stock": ["search_web"],
    "เสื้อ": ["search_web"],
    "ความรู้": ["extract_knowledge_matrix", "save_to_memory", "search_web", "pull_research_wall"],
    "knowledge": ["extract_knowledge_matrix", "save_to_memory", "pull_research_wall"],

    # สภาพอากาศ
    "สภาพอากาศ": ["get_weather"],
    "อากาศ": ["get_weather"],
    "พยากรณ์อากาศ": ["get_weather"],
    "ฝน": ["get_weather"],
    "ฝนตก": ["get_weather"],
    "weather": ["get_weather"],

    # เพลงและดนตรี
    "เพลง": ["search_web", "play_music"],
    "เปิดเพลง": ["play_music"],
    "ดนตรี": ["play_music"],
    "music": ["play_music"],
    "song": ["play_music"],
    "จังหวะ": ["play_music"],
    "คอร์ด": ["search_web"],
    "คอร์ดเพลง": ["search_web"],
    "เนื้อเพลง": ["search_web"],
    "แท็บ": ["search_web"],
    "กีตาร์": ["search_web"],
    "guitar": ["search_web"],
    "chord": ["search_web"],
    "lyrics": ["search_web"],

    # อุปกรณ์ iOS และระบบแจ้งเตือน
    "ไอโฟน": ["icloud_controller", "pushcut_trigger"],
    "โทรศัพท์มือถือ": ["icloud_controller", "pushcut_trigger"],
    "มือถือ": ["icloud_controller", "pushcut_trigger"],
    "iphone": ["icloud_controller", "pushcut_trigger"],
    "ios": ["icloud_controller", "pushcut_trigger"],
    "icloud": ["icloud_controller"],
    "แจ้งเตือน": ["pushcut_trigger"],
    "เตือน": ["pushcut_trigger", "schedule_task"],
    "notification": ["pushcut_trigger"],
    "pushcut": ["pushcut_trigger"],

    # ตั้งเวลา ปฏิทิน และงานตามกำหนด
    "ตั้งเวลา": ["schedule_task"],
    "นัด": ["schedule_task"],
    "นัดหมาย": ["schedule_task"],
    "เตือนความจำ": ["schedule_task", "pushcut_trigger"],
    "schedule": ["schedule_task"],
    "reminder": ["schedule_task"],
    "timer": ["schedule_task"],

    # เครือข่าย เน็ตเวิร์ก และ LAN HTTP Device Control
    "เน็ต": ["scan_local_network"],
    "เครือข่าย": ["scan_local_network"],
    "ไวไฟ": ["scan_local_network"],
    "wifi": ["scan_local_network"],
    "network": ["scan_local_network"],
    "lan": ["scan_local_network", "send_lan_http_request"],
    "ไอพี": ["scan_local_network", "send_lan_http_request"],
    "ip": ["scan_local_network", "send_lan_http_request"],
    "192.168.": ["send_lan_http_request"],
    "http://10.": ["send_lan_http_request"],
    "http://172.": ["send_lan_http_request"],

    # ไมโครคอนโทรลเลอร์ วงจรอิเล็กทรอนิกส์ และงานช่าง
    "esp32": ["flash_esp32_firmware", "send_lan_http_request", "pull_research_wall"],
    "บอร์ด": ["flash_esp32_firmware"],
    "ไมโครคอนโทรลเลอร์": ["flash_esp32_firmware"],
    "แฟลชบอร์ด": ["flash_esp32_firmware"],
    "firmware": ["flash_esp32_firmware"],
    "วงจร": ["reverse_engineer_schematic", "generate_bom_from_circuit", "get_assembly_blueprint"],
    "แผงวงจร": ["reverse_engineer_schematic", "generate_bom_from_circuit"],
    "circuit": ["reverse_engineer_schematic", "generate_bom_from_circuit"],
    "schematic": ["reverse_engineer_schematic"],
    "bom": ["generate_bom_from_circuit"],
    "พิมพ์เขียว": ["get_assembly_blueprint", "reverse_engineer_schematic"],
    "blueprint": ["get_assembly_blueprint"],
    "คลัง": ["manage_lab_inventory", "pull_research_wall"],
    "อุปกรณ์": ["manage_lab_inventory", "send_lan_http_request", "list_devices", "register_new_device", "control_registered_device"],
    "เพิ่มอุปกรณ์": ["register_new_device"],
    "เพิ่มเครื่อง": ["register_new_device"],
    "เครื่องปริ้น": ["register_new_device", "control_registered_device"],
    "3d printer": ["register_new_device", "control_registered_device"],
    "ลงทะเบียนอุปกรณ์": ["register_new_device"],
    "เชื่อมอุปกรณ์": ["register_new_device", "control_registered_device"],
    "เชื่อมทีวี": ["register_new_device", "control_registered_device"],
    "เชื่อมเข้า": ["register_new_device"],
    "ทีวี": ["register_new_device", "control_registered_device"],
    "arduino": ["register_new_device", "control_registered_device", "flash_esp32_firmware"],
    "จำบอร์ด": ["register_new_device"],
    "จดจำอุปกรณ์": ["register_new_device"],
    "อุปกรณ์ใหม่": ["register_new_device"],
    "ต่อกับ": ["register_new_device", "control_registered_device"],
    "รายการอุปกรณ์": ["list_devices"],
    "สั่งอุปกรณ์": ["control_registered_device"],
    "แว่น ar": ["register_new_device", "control_registered_device"],
    "ar glasses": ["register_new_device", "control_registered_device"],
    "register device": ["register_new_device"],
    "add device": ["register_new_device"],
    "my devices": ["list_devices"],
    "inventory": ["manage_lab_inventory"],
    "แล็บ": ["manage_lab_inventory"],
    "ชุดเกราะ": ["open_suit_designer"],
    "เกราะ": ["open_suit_designer"],
    "suit": ["open_suit_designer"],
    "ironman": ["open_suit_designer"],

    # โฮโลแกรม และ Dynamic Island
    "โฮโลแกรม": ["generate_and_render_hologram", "get_spatial_reconstruction", "search_spatial_map"],
    "hologram": ["generate_and_render_hologram"],
    "3d": ["generate_and_render_hologram", "get_spatial_reconstruction"],
    "สามมิติ": ["generate_and_render_hologram", "get_spatial_reconstruction"],
    "spatial": ["get_spatial_reconstruction", "search_spatial_map"],
    "ไอส์แลนด์": ["toggle_island"],
    "dynamic island": ["toggle_island"],
    "เกาะ": ["toggle_island"],
    "เปลี่ยนสกิน": ["set_island_skin"],
    "สกิน": ["set_island_skin"],
    "skin": ["set_island_skin"],

    # ระบบเรียนรู้ตนเอง และปรับแต่ง Tool
    "เครื่องมือ": ["self_patch_system", "generate_new_tool", "delete_custom_tool"],
    "tool": ["self_patch_system", "generate_new_tool", "delete_custom_tool"],
    "สร้างทูล": ["generate_new_tool"],
    "แพตช์": ["self_patch_system"],
    "แก้ไขตัวเอง": ["self_patch_system"],
    "patch": ["self_patch_system"],
    "เรียนรู้": ["trigger_learning_cycle", "run_evolution_scan"],
    "วิวัฒนาการ": ["run_evolution_scan", "trigger_learning_cycle"],
    "evolution": ["run_evolution_scan", "trigger_learning_cycle"],
    "ความเสี่ยง": ["get_neural_risk_analysis"],

    # หน่วยความจำ และโปรไฟล์ผู้ใช้
    "โปรไฟล์": ["update_user_profile", "save_to_memory"],
    "ข้อมูลส่วนตัว": ["update_user_profile"],
    "profile": ["update_user_profile"],
    "บันทึก": ["save_to_memory", "manage_mission_log"],
    "จดจำ": ["save_to_memory"],
    "ความจำ": ["save_to_memory", "pull_research_wall"],
    "โน้ต": ["save_to_memory", "pull_research_wall"],
    "จำว่า": ["save_to_memory"],
    "remember": ["save_to_memory"],
    "ภารกิจ": ["manage_mission_log"],
    "mission": ["manage_mission_log"],

    # การวิเคราะห์เชิงลึก
    "วิเคราะห์": ["analyze_with_deep_thought", "synaptic_code_analyzer", "analyze_molecular_structure"],
    "analyze": ["analyze_with_deep_thought", "synaptic_code_analyzer"],
    "คิดลึก": ["analyze_with_deep_thought"],
    "deep thought": ["analyze_with_deep_thought"],
    "โมเลกุล": ["analyze_molecular_structure"],
    "สารเคมี": ["analyze_molecular_structure"],
    "molecular": ["analyze_molecular_structure"],

    # เมนูพิเศษ และโปรโตคอล
    "หิว": ["emergency_pizza_order"],
    "สั่งอาหาร": ["emergency_pizza_order"],
    "พิซซ่า": ["emergency_pizza_order"],
    "pizza": ["emergency_pizza_order"],
    "โปรโตคอล": ["execute_nachapol_protocol"],
    "ณชพล": ["execute_nachapol_protocol"],
    "nachapol": ["execute_nachapol_protocol"],

    # เกม และโปรโตคอลเกม (Game Protocols - Engine 1)
    "เกม": ["manage_game_protocol", "control_computer_agent"],
    "โหลดเกม": ["manage_game_protocol"],
    "ดาวน์โหลดเกม": ["manage_game_protocol"],
    "เปิดเกม": ["manage_game_protocol"],
    "เล่นเกม": ["manage_game_protocol"],
    "game": ["manage_game_protocol"],
    "gaming": ["manage_game_protocol"],
    "steam": ["manage_game_protocol"],
    "สตรีม": ["manage_game_protocol"],
    "pubg": ["manage_game_protocol"],
    "พับจี": ["manage_game_protocol"],
    "gta": ["manage_game_protocol"],
    "จีทีเอ": ["manage_game_protocol"],
    "valorant": ["manage_game_protocol"],
    "วาโล": ["manage_game_protocol"],
    "วาโลแรนต์": ["manage_game_protocol"],
    "dota": ["manage_game_protocol"],
    "ดอทเอ": ["manage_game_protocol"],
    "cs2": ["manage_game_protocol"],
    "csgo": ["manage_game_protocol"],
    "เคาน์เตอร์": ["manage_game_protocol"],
    "roblox": ["manage_game_protocol"],
    "โรบล็อกซ์": ["manage_game_protocol"],
    "minecraft": ["manage_game_protocol"],
    "มายคราฟ": ["manage_game_protocol"],
    "apex": ["manage_game_protocol"],
    "เอเปก": ["manage_game_protocol"],
    "เกมส์": ["manage_game_protocol"],
    "ติดตั้งเกม": ["manage_game_protocol"],

    # โซเชียลมีเดีย และงานหน้าจอ (Social Media & Agentic Vision - Engine 2)
    "ig": ["control_social_media", "control_computer_agent"],
    "instagram": ["control_social_media", "control_computer_agent"],
    "ไอจี": ["control_social_media", "control_computer_agent"],
    "สตอรี่": ["control_social_media", "control_computer_agent"],
    "story": ["control_social_media", "control_computer_agent"],
    "ลงสตอรี่": ["control_social_media", "control_computer_agent"],
    "โพสต์": ["control_social_media", "control_computer_agent"],
    "ทัก": ["control_social_media", "control_computer_agent"],
    "แชท": ["control_social_media", "control_computer_agent"],
    "ส่งข้อความ": ["control_social_media", "control_computer_agent"],
    "line": ["control_social_media", "control_computer_agent"],
    "ไลน์": ["control_social_media", "control_computer_agent"],
    "discord": ["manage_windows_processes", "control_social_media", "control_computer_agent"],
    "ดิสคอร์ด": ["manage_windows_processes", "control_social_media", "control_computer_agent"],
    "บอท": ["manage_windows_processes", "get_server_telemetry"],
    "รันอยู่ไหม": ["manage_windows_processes", "get_server_telemetry"],
    "เปิดอยู่ไหม": ["manage_windows_processes", "get_server_telemetry"],
    "โปรเซส": ["manage_windows_processes", "os_control"],
    "เปิดอยู่บ้าง": ["manage_windows_processes"],
    "โปรแกรมอะไร": ["manage_windows_processes"],
    "แอปอะไร": ["manage_windows_processes"],
    "รายการโปรแกรม": ["manage_windows_processes"],
    "ลิสโปรแกรม": ["manage_windows_processes"],
    "สถานะบอท": ["manage_windows_processes", "get_server_telemetry"],
    "messenger": ["control_social_media", "control_computer_agent"],
    "เฟส": ["control_social_media", "control_computer_agent"],
    "facebook": ["control_social_media", "control_computer_agent"],
    "telegram": ["control_social_media", "control_computer_agent"],
    "เทเลแกรม": ["control_social_media", "control_computer_agent"],
    "whatsapp": ["control_social_media", "control_computer_agent"],
    "วอตส์แอป": ["control_social_media", "control_computer_agent"],
    "slack": ["control_social_media", "control_computer_agent"],
    "สแลก": ["control_social_media", "control_computer_agent"],
    "teams": ["control_social_media", "control_computer_agent"],
    "twitter": ["control_social_media", "control_computer_agent"],
    "ทวิตเตอร์": ["control_social_media", "control_computer_agent"],
    "tiktok": ["control_social_media", "control_computer_agent"],
    "ติ๊กต็อก": ["control_social_media", "control_computer_agent"],
    "wechat": ["control_social_media", "control_computer_agent"],
    "ส่งแชท": ["control_social_media", "control_computer_agent"],
    "ทักไป": ["control_social_media", "control_computer_agent"],
    "พิมพ์บอก": ["control_social_media", "control_computer_agent"],
    "ส่งข้อความหา": ["control_social_media", "control_computer_agent"],
    "ทักหา": ["control_social_media", "control_computer_agent"],

    # ควบคุมคอมพิวเตอร์ และ Agentic UI / Browser Automation
    "ควบคุมคอม": ["control_computer_agent", "gui_control", "os_control"],
    "ควบคุมคอมพิวเตอร์": ["control_computer_agent", "gui_control", "os_control"],
    "สั่งงานคอม": ["control_computer_agent", "gui_control", "os_control"],
    "สั่งงานคอมพิวเตอร์": ["control_computer_agent", "gui_control", "os_control"],
    "agentic": ["control_computer_agent", "gui_control"],
    "เปิด": ["control_computer_agent"],
    "เปิดแอพ": ["control_computer_agent"],
    "เปิดแอป": ["control_computer_agent"],
    "เปิดโปรแกรม": ["control_computer_agent"],
    "แอพ": ["control_computer_agent"],
    "แอป": ["control_computer_agent"],
    "โปรแกรม": ["control_computer_agent", "run_python_code", "execute_command_in_terminal"],
    "พิมพ์ให้": ["gui_control", "control_computer_agent"],
    "เบราว์เซอร์": ["control_computer_agent", "search_web", "browse_website"],
    "เปิดเบราว์เซอร์": ["control_computer_agent", "search_web", "browse_website"],
    "เบราเซอร์": ["control_computer_agent", "search_web", "browse_website"],
    "browser": ["control_computer_agent", "search_web", "browse_website"],
    "chrome": ["control_computer_agent", "search_web", "browse_website"],
    "โครม": ["control_computer_agent", "search_web", "browse_website"],
    "เปิดเว็บ": ["control_computer_agent", "browse_website", "search_web"],
    "เปิดหน้าเว็บ": ["control_computer_agent", "browse_website", "search_web"],
    "ปิดแท็บ": ["control_computer_agent", "execute_computer_action"],
    "เปิดแท็บใหม่": ["control_computer_agent", "execute_computer_action"],
    "แท็บใหม่": ["control_computer_agent", "execute_computer_action"],
    "สลับแท็บ": ["control_computer_agent", "execute_computer_action"],
    "แท็บถัดไป": ["control_computer_agent", "execute_computer_action"],
    "แท็บก่อนหน้า": ["control_computer_agent", "execute_computer_action"],
    "คืนแท็บ": ["control_computer_agent", "execute_computer_action"],
    "รีเฟรช": ["control_computer_agent", "execute_computer_action"],
    "โหลดหน้าใหม่": ["control_computer_agent", "execute_computer_action"],
    "ปิดหน้าต่าง": ["control_computer_agent", "execute_computer_action"],
    "ย่อหน้าต่าง": ["control_computer_agent", "execute_computer_action"],
    "ย้อนกลับ": ["control_computer_agent", "execute_computer_action"],
    "close tab": ["control_computer_agent", "execute_computer_action"],
    "new tab": ["control_computer_agent", "execute_computer_action"],
    "switch tab": ["control_computer_agent", "execute_computer_action"],
    "refresh": ["control_computer_agent", "execute_computer_action"],
}

_ESSENTIAL_TOOLS = {
    "execute_nachapol_protocol",
    "manage_mission_log",
    "generate_new_tool",
    "save_to_memory",
    "search_web",
}

_THAI_PHONE_RE = re.compile(
    r"(?:0[689]\d{8}|0[689][-\s]?\d{4}[-\s]?\d{4}|0[689]\d{1}[-\s]?\d{3}[-\s]?\d{4}"
    r"|0[23457]\d{7}|0[23457][-\s]?\d{3}[-\s]?\d{4}|\+66\d{8,9})"
)


def get_relevant_tools(user_text: str, all_tools: Sequence[Any]) -> List[Any]:
    """[SMART TOOL ROUTER] กรองเครื่องมือเฉพาะที่จำเป็นเพื่อประหยัด Token"""
    low = (user_text or "").lower()
    selected_tool_names = set(_ESSENTIAL_TOOLS)

    for kw, tools in _KEYWORD_TOOL_MAPPING.items():
        if kw in low:
            selected_tool_names.update(tools)

    if _THAI_PHONE_RE.search(low):
        selected_tool_names.update({"check_scam_phone_number", "search_web"})

    if len(selected_tool_names) == len(_ESSENTIAL_TOOLS):
        selected_tool_names.update({"search_web", "search_wikipedia"})

    res: List[Any] = []
    seen = set()
    for t in all_tools:
        nm = _get_tool_name(t)
        # Always pass hot-reloaded dynamic tools (e.g. device_<id> adapters) so newly learned devices stay reachable
        is_dyn = bool(isinstance(t, dict) and t.get("is_dynamic"))
        if (nm in selected_tool_names or is_dyn) and nm not in seen:
            seen.add(nm)
            res.append(t)
    return res


_INSTANT_REFLEX_KEYWORDS = (
    # คำทักทายและเรียกหา
    "สวัสดี", "หวัดดี", "ฮัลโหล", "เฮลโล", "hello", "hi", "hey", "โย่", "ว่าไง", "ฮาย",
    "สบายดีไหม", "สบายดีมั้ย", "เป็นไงบ้าง", "เป็นไง", "สบายดี", "ทำไรอยู่", "กินข้าวยัง",
    "อรุณสวัสดิ์", "ราตรีสวัสดิ์", "ฝันดี", "ฝันดีนะ", "นอนยัง", "ตื่นยัง",
    # ขอบคุณและบอกลา
    "ขอบคุณ", "ขอบใจ", "ขอบใจมาก", "ขอบคุณครับ", "ขอบคุณนะ", "thanks", "thank you",
    "บาย", "บ๊ายบาย", "ไว้เจอกัน", "ไปละ", "ไปแล้วนะ",
    # อารมณ์ คำชม และหยอกล้อ
    "555", "5555", "ฮ่าๆ", "ฮ่าๆๆ", "เก่งมาก", "สุดยอด", "ยอดเยี่ยม", "ดีมาก", "เยี่ยม",
    "เจ๋งมาก", "เจ๋งเป้ง", "กวนนะเรา", "กวนจัง", "น่ารัก", "น่ารักจัง", "ฉลาดมาก", "เท่มาก",
    # ถามไถ่สถานะ
    "เหนื่อยไหม", "ง่วงไหม", "เหงา", "คุยกันหน่อย", "รู้สึกยังไง", "พร้อมไหม", "พร้อมยัง",
    "ว่างไหม", "ว่างมั้ย", "อยู่ไหม", "อยู่มั้ย", "อยู่ป่าว",
)

_STRICT_ACTION_KEYWORDS = (
    # แอ็กชันหลักและการค้นหา
    "เปิด", "ปิด", "ค้นหา", "ค้น", "สืบค้น", "กูเกิ้ล", "google", "เสิร์ช", "search",
    "wiki", "วิกิ", "wikipedia", "เช็ค", "ตรวจ", "ตรวจสอบ",
    # ROSE Native HUD, Skydive Hybrid Copilot & Deep Product Intel
    "กางข้อมูล", "กางการ์ด", "แสดงการ์ด", "ปิดการ์ด", "เคลียร์การ์ด", "research wall",
    "ค้นลึก", "รีวิวสินค้า", "รีวิว", "วงวัตถุ", "ไฮไลท์", "highlight", "ตีกรอบ",
    "ชี้ให้", "ชี้ปุ่ม", "ชี้เป้า", "ช่วยชี้", "อยู่ตรงไหน", "กดตรงไหน", "คลิกตรงไหน", "วงให้", "วงปุ่ม", "สอนกด", "สอนใช้", "สอนผม", "ล้างวง", "show me", "skydive", "สกายไดฟ์",
    "วิเคราะห์วิดีโอ", "วิเคราะห์คลิป", "สรุปคลิป", "สรุปวิดีโอ", "ดูคลิป", "สตรีมจอ", "แชร์จอ", "แชร์หน้าจอ", "ดูจอสด", "ดูหน้าจอสด", "หยุดสตรีม", "หยุดแชร์",
    "เพิ่มอุปกรณ์", "เพิ่มเครื่อง", "ลงทะเบียนอุปกรณ์", "เชื่อมอุปกรณ์", "เชื่อมทีวี", "เชื่อมเข้า", "จำบอร์ด", "จดจำอุปกรณ์", "รายการอุปกรณ์", "สั่งอุปกรณ์", "แว่น ar", "register device",
    # รูปภาพ กล้อง และการมองเห็นหน้าจอ
    "รูป", "ภาพ", "รูปภาพ", "วาด", "วาดรูป", "วาดภาพ", "สร้างรูป", "สร้างภาพ", "เสกรูป",
    "หารูป", "ขอรูป", "ดูรูป", "image", "photo", "picture", "วอลเปเปอร์", "wallpaper",
    "สแกน", "แคป", "ถ่ายรูป", "screenshot", "กล้อง",
    "ดูจอ", "ดูหน้าจอ", "ดูจอผม", "ดูหน้าจอผม", "ดูที่จอ", "ดูบนจอ", "หน้าจอ", "บนจอ",
    "สแกนหน้าจอ", "วิเคราะห์หน้าจอ", "แคปจอ", "อ่านจอ", "มองจอ", "สแกนจอ", "ช่วยดูจอ", "ช่วยดูหน้าจอ",
    # ดนตรี คอร์ดเพลง และสื่อบันเทิง
    "คอร์ด", "คอร์ดเพลง", "แท็บ", "แท็บกีตาร์", "แท็บเพลง", "เนื้อเพลง", "chord", "lyrics",
    "เพลง", "เปิดเพลง", "เล่นเพลง", "ยูทูป", "youtube", "spotify",
    # การยืนยันคำสั่ง (HITL)
    "ยืนยัน", "ยกเลิก", "ตกลง", "อนุมัติ", "จัดไป", "ทำเลย", "ok", "yes", "no", "cancel", "โอเค",
    # โค้ด ฮาร์ดแวร์ ระบบ และคอมพิวเตอร์
    "รัน", "โค้ด", "แก้โค้ด", "เขียนโค้ด", "code", "run", "debug", "บั๊ก", "เทสต์",
    "สเปก", "สเปค", "cpu", "ram", "gpu", "แรม", "การ์ดจอ", "แบต", "แบตเตอรี่",
    "รีสตาร์ท", "รีเซ็ต", "restart", "shutdown", "ปิดคอม", "ชัตดาวน์", "คำนวณ",
    "เคลียร์แรม", "ล้างแรม", "คืนแรม", "free ram", "clean ram", "เคลียร์หน่วยความจำ",
    "ลดแรม", "คืนหน่วยความจำ", "ปิดแอป", "ปิดโปรแกรม",
    "steam", "สตีม", "สตรีม", "คลังเกม", "คลัง", "เปิดเกม", "เปิดแอพ", "เปิดแอป",
    # สมาร์ทโฮมและอุปกรณ์
    "ไฟห้อง", "หลอดไฟ", "แอร์", "พัดลม", "สวิตช์", "ปลั๊ก", "ทีวี", "tv", "ประตู", "ล็อก", "ปลดล็อก",
    # ยูทิลิตี้ ข้อมูลสด และการแจ้งเตือน
    "สภาพอากาศ", "อากาศ", "อุณหภูมิ", "ฝนตก", "ฝน", "พยากรณ์", "น้ำท่วม", "น้ำหลาก",
    "ระดับน้ำ", "พายุ", "weather", "flood", "ข่าว", "หุ้น", "ราคา",
    "เตือน", "ตั้งปลุก", "นาฬิกาปลุก", "จับเวลา", "แปล", "แปลภาษา", "translate", "ไลน์", "line",
    # การจัดการโมเดล AI และสลับสมอง
    "สลับโมเดล", "เปลี่ยนโมเดล", "สลับไปใช้", "สลับมาใช้", "เปลี่ยนไปใช้", "เปลี่ยนมาใช้",
    "เปลี่ยนเป็น", "สลับเป็น", "ใช้โมเดล", "โมเดลอะไร", "สถานะโมเดล",
    "gemini", "groq", "ollama", "เจมินาย", "gpt", "จีพีที", "120b",
)


def analyze_system_1_routing(
    user_message: str,
    load_history_fn: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    groq_api_key: Optional[str] = None,
) -> bool:
    """
    วิเคราะห์อย่างรวดเร็ว (Reflex Fast-Path) ว่าประโยคนี้ต้องการใช้ Tool หรือไม่
    - return True  -> System 1 (สนทนาทั่วไป ตอบเร็ว)
    - return False -> System 2 (LangGraph + Tools)
    """
    try:
        msg_lower = (user_message or "").lower().strip()

        if any(ak in msg_lower for ak in _STRICT_ACTION_KEYWORDS):
            return False

        if any(rk in msg_lower for rk in _INSTANT_REFLEX_KEYWORDS):
            return True

        if re.search(r"\d{3,}", msg_lower) or re.search(r"0\d{1,2}[-\s]?\d{3,4}[-\s]?\d{3,4}", msg_lower):
            logger.info(f"[ROUTING] Data/numeric payload detected in '{user_message}' -> System 2 (Context preserved)")
            return False

        has_letters = bool(re.search(r"[a-zA-Zก-๙]", msg_lower))
        if len(msg_lower) <= 15 and has_letters:
            if callable(load_history_fn):
                try:
                    recent_hist = load_history_fn()[-1:]
                    if recent_hist and recent_hist[-1].get("role") == "assistant":
                        last_reply = str(recent_hist[-1].get("content", ""))
                        if any(
                            q_word in last_reply
                            for q_word in ("กรุณา", "ขอ", "เบอร์", "หมายเลข", "ไหมครับ", "มั้ยครับ", "อะไรครับ", "ไหนครับ")
                        ):
                            logger.info("[ROUTING] Follow-up answer to assistant inquiry -> System 2")
                            return False
                except Exception:
                    pass
            return True

        from jarvis_core.ai_router import get_active_model

        if get_active_model() != "groq":
            return False

        api_key = (groq_api_key if groq_api_key is not None else os.getenv("GROQ_API_KEY") or "").strip().strip('"').strip("'")
        if not api_key:
            return False

        from groq import Groq

        client = Groq(api_key=api_key, max_retries=0)
        routing_model = os.getenv("GROQ_FAST_MODEL", "qwen/qwen3.8-27b")
        response = client.chat.completions.create(
            model=routing_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a Routing Classifier. Reply ONLY with 'TRUE' if the user message is casual chit-chat, "
                        "greeting, general banter, or conversation requiring NO tools or external device controls. "
                        "Reply ONLY with 'FALSE' if the user asks you to take an action, control smart devices, "
                        "search online, or inspect files/hardware."
                    ),
                },
                {"role": "user", "content": f"Message: {user_message}"},
            ],
            temperature=0.0,
            max_tokens=10,
        )
        ans = (response.choices[0].message.content or "").strip().upper()
        return "TRUE" in ans
    except Exception as e:
        logger.error(f"Routing Error: {e}")
        return False
