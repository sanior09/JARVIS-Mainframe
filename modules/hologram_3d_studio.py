"""
Module: modules/hologram_3d_studio.py
Description:
  J.A.R.V.I.S. 3D Hologram & CAD Engineering Studio Subsystem (Thai-First Command Engine).
  Provides procedural 3D assembly catalogs (คอมพิวเตอร์เกมมิ่ง RTX 5090, เครื่องยนต์เจ็ท TF-02,
  เตาปฏิกรณ์อาร์ค MK 85 และระบบสร้างโมเดล 3 มิติด้วย AI), state synchronization,
  natural Thai voice/text command routing (แยกชิ้นส่วน, ประกอบกลับ, เต็มกำลัง, ดูทิศทางลม,
  โหมดเอ็กซเรย์, ตรวจสอบชิ้นส่วน), and Flask REST endpoints.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional

from flask import Blueprint, Flask, jsonify, request

logger = logging.getLogger("JARVIS.Subsystems.Hologram3DStudio")

MODELS_CATALOG: Dict[str, Dict[str, Any]] = {
    "gaming_pc": {
        "id": "gaming_pc",
        "title": "คอมพิวเตอร์เกมมิ่ง · RTX 5090",
        "subtitle": "เคส NZXT H9 Flow · เมนบอร์ด ROG STRIX · การ์ดจอ GeForce RTX 5090",
        "parts_count": 10,
        "primitives_count": 42,
        "idle_temps": {"cpu": 36, "gpu": 42, "coolant": 31, "ram": 35, "psu": 38, "vrm": 41},
        "power_temps": {"cpu": 71, "gpu": 74, "coolant": 45, "ram": 48, "psu": 52, "vrm": 64},
        "build_steps": [
            "วางโครงสร้างเคสหลัก",
            "ติดตั้งพาวเวอร์ซัพพลาย",
            "ยึดเมนบอร์ดเข้ากับโครง",
            "ติดตั้งซีพียูลงซ็อกเก็ต",
            "เสียบหน่วยความจำแรม DDR5",
            "ติดตั้งไดรฟ์ NVMe SSD",
            "ติดตั้งการ์ดจอ RTX 5090",
            "ติดตั้งชุดระบายความร้อนด้วยน้ำ",
            "ติดตั้งพัดลมระบายอากาศ",
            "ปิดแผงกระจกนิรภัย",
            "กำลังเปิดเครื่อง...",
        ],
        "components": [
            {
                "id": "case_frame",
                "name": "NZXT H9 Dual-Chamber Chassis",
                "thai_name": "เคสกระจกนิรภัย Dual-Chamber NZXT H9",
                "category": "โครงสร้างเคส",
                "badge": "เคส NZXT H9",
                "aliases_th": ["เคส", "ตัวถัง", "กรอบเคส", "กระจก", "โครงเคส"],
                "description_en": "โครงสร้างเคสกระจกใสสองห้อง แยกสัดส่วนการไหลเวียนอากาศและพาวเวอร์ซัพพลายชัดเจนครับท่าน",
                "description_th": "โครงสร้างเคสกระจกใสสองห้อง แยกสัดส่วนการไหลเวียนอากาศและพาวเวอร์ซัพพลายชัดเจนครับท่าน",
                "specs": {"วัสดุ": "เหล็ก SGCC และกระจกนิรภัย", "รองรับหม้อน้ำ": "สูงสุด 360mm ด้านบน/ข้าง", "ขนาด": "ATX Mid-Tower"},
                "explode_vector": [-1.8, 0.2, 1.4],
                "anchor": [-1.6, 0.9, 0.9],
                "base_temp_c": 29,
                "load_temp_c": 38,
            },
            {
                "id": "motherboard",
                "name": "ROG STRIX Z890 Motherboard",
                "thai_name": "เมนบอร์ด ROG STRIX Z890",
                "category": "แผงวงจรหลัก",
                "badge": "เมนบอร์ด ROG",
                "aliases_th": ["เมนบอร์ด", "บอร์ด", "แผงวงจร", "แผงวงจรหลัก"],
                "description_en": "แผงวงจรหลักเชื่อมต่อ PCIe 5.0 ภาคจ่ายไฟและช่องแรมความเร็วสูงทั้งหมดครับท่าน",
                "description_th": "แผงวงจรหลักเชื่อมต่อ PCIe 5.0 ภาคจ่ายไฟและช่องแรมความเร็วสูงทั้งหมดครับท่าน",
                "specs": {"ซ็อกเก็ต": "LGA 1851", "สล็อต PCIe": "Gen 5.0 x16", "ภาคจ่ายไฟ": "20+2+2 เฟส"},
                "explode_vector": [0.0, 0.0, -1.3],
                "anchor": [-0.5, 0.35, -0.5],
                "base_temp_c": 35,
                "load_temp_c": 54,
            },
            {
                "id": "cpu_cooler",
                "name": "NZXT Kraken Elite AIO Pump LCD",
                "thai_name": "ชุดระบายความร้อนด้วยน้ำ CPU (AIO LCD)",
                "category": "ชุดระบายความร้อน",
                "badge": "ปั๊มน้ำ CPU LCD",
                "aliases_th": ["ซีพียู", "ชุดน้ำ", "ปั๊มน้ำ", "คูลเลอร์", "จอ lcd", "ระบายความร้อนซีพียู", "ตัวระบายความร้อน"],
                "description_en": "บล็อกปั๊มน้ำ CPU พร้อมหน้าปัด LCD รายงานอุณหภูมิแกนกลางแบบเรียลไทม์ครับท่าน",
                "description_th": "บล็อกปั๊มน้ำ CPU พร้อมหน้าปัด LCD รายงานอุณหภูมิแกนกลางแบบเรียลไทม์ครับท่าน",
                "specs": {"หน้าจอ": "IPS 2.36 นิ้ว 640x640", "รอบปั๊มน้ำ": "800-2,800 RPM", "สายยาง": "ไนลอนถักป้องกันการระเหย"},
                "explode_vector": [-0.3, 0.7, 1.5],
                "anchor": [-0.15, 0.55, 0.35],
                "base_temp_c": 36,
                "load_temp_c": 71,
            },
            {
                "id": "top_radiator",
                "name": "360mm Dual-Fin Top Radiator",
                "thai_name": "หม้อน้ำระบายความร้อน 360mm ด้านบน",
                "category": "แผงหม้อน้ำ",
                "badge": "หม้อน้ำ 360mm",
                "aliases_th": ["หม้อน้ำ", "เรดิเอเตอร์", "หม้อน้ำด้านบน", "แผงหม้อน้ำ"],
                "description_en": "แผงหม้อน้ำอะลูมิเนียมด้านบน ทำหน้าที่ระบายความร้อนสะสมจากน้ำหล่อเย็นออกนอกเคสครับท่าน",
                "description_th": "แผงหม้อน้ำอะลูมิเนียมด้านบน ทำหน้าที่ระบายความร้อนสะสมจากน้ำหล่อเย็นออกนอกเคสครับท่าน",
                "specs": {"ขนาด": "394 x 121 x 27 มม.", "พัดลม": "120mm แรงดันสถิต 3 ตัว", "การระบายความร้อน": "รองรับ 350W+ TDP"},
                "explode_vector": [0.0, 1.75, 0.0],
                "anchor": [0.1, 1.45, 0.15],
                "base_temp_c": 31,
                "load_temp_c": 45,
            },
            {
                "id": "ram_modules",
                "name": "64GB DDR5-6400 Quad-DIMM Kit",
                "thai_name": "หน่วยความจำ RAM DDR5 4 แถว (64GB)",
                "category": "หน่วยความจำหลัก",
                "badge": "แรม DDR5 64GB",
                "aliases_th": ["แรม", "หน่วยความจำ", "เมมโมรี่", "ddr5"],
                "description_en": "หน่วยความจำหลัก DDR5 ความเร็วสูง 4 แถว สำหรับประมวลผลข้อมูลและบัฟเฟอร์ AI ความเร็วสูงครับท่าน",
                "description_th": "หน่วยความจำหลัก DDR5 ความเร็วสูง 4 แถว สำหรับประมวลผลข้อมูลและบัฟเฟอร์ AI ความเร็วสูงครับท่าน",
                "specs": {"ความจุ": "64 GB (4x16GB)", "ความเร็วบัส": "6400 MT/s", "ค่าหน่วงเวลา": "CL32"},
                "explode_vector": [-0.3, 0.45, 1.85],
                "anchor": [-0.72, 0.55, 0.25],
                "base_temp_c": 35,
                "load_temp_c": 48,
            },
            {
                "id": "gpu_rtx5090",
                "name": "NVIDIA GeForce RTX 5090",
                "thai_name": "การ์ดจอ NVIDIA GeForce RTX 5090",
                "category": "การ์ดจอ",
                "badge": "การ์ดจอ RTX 5090",
                "aliases_th": ["การ์ดจอ", "จีพียู", "อาร์ทีเอ็กซ์", "5090", "การ์ดแสดงผล"],
                "description_en": "มันสร้างทุกเฟรมภาพที่คุณเห็นครับ นี่คือ GeForce RTX 5090 จาก NVIDIA การ์ดจอระดับเรือธงที่เร็วที่สุดครับท่าน",
                "description_th": "มันสร้างทุกเฟรมภาพที่คุณเห็นครับ นี่คือ GeForce RTX 5090 จาก NVIDIA การ์ดจอระดับเรือธงที่เร็วที่สุดครับท่าน",
                "specs": {"สถาปัตยกรรม": "Blackwell GB202", "แรมการ์ดจอ": "32GB GDDR7 (512-bit)", "กำลังไฟ": "575W TGP · พัดลมคู่"},
                "explode_vector": [-0.3, -0.35, 2.2],
                "anchor": [0.0, -0.25, 0.55],
                "base_temp_c": 42,
                "load_temp_c": 74,
            },
            {
                "id": "intake_fans",
                "name": "Triple 120mm Side Intake Array",
                "thai_name": "พัดลมดูดอากาศเย็นด้านข้าง 3 ตัว",
                "category": "พัดลมดูดอากาศ",
                "badge": "พัดลมดูดลมเข้า",
                "aliases_th": ["พัดลม", "พัดลมดูดลม", "พัดลมด้านข้าง", "พัดลมเคส"],
                "description_en": "พัดลม 3 ตัวด้านข้าง ดูดอากาศเย็นจากภายนอกไหลผ่านการ์ดจอและภาคจ่ายไฟอย่างต่อเนื่องครับท่าน",
                "description_th": "พัดลม 3 ตัวด้านข้าง ดูดอากาศเย็นจากภายนอกไหลผ่านการ์ดจอและภาคจ่ายไฟอย่างต่อเนื่องครับท่าน",
                "specs": {"ความเร็วรอบ": "600 - 2,200 RPM", "ปริมาณลม": "78.8 CFM ต่อตัว", "ลูกปืน": "Fluid Dynamic"},
                "explode_vector": [1.85, 0.0, 0.4],
                "anchor": [1.25, 0.15, 0.2],
                "base_temp_c": 27,
                "load_temp_c": 34,
            },
            {
                "id": "nvme_drive",
                "name": "Samsung 990 PRO Gen5 NVMe SSD",
                "thai_name": "คลังข้อมูลความเร็วสูง Samsung NVMe SSD",
                "category": "พื้นที่จัดเก็บข้อมูล",
                "badge": "SSD NVMe 4TB",
                "aliases_th": ["เอสเอสดี", "ไดรฟ์", "ที่เก็บข้อมูล", "ความจุ", "ssd", "nvme"],
                "description_en": "ไดรฟ์ NVMe SSD ความเร็วสูง พร้อมฮีตซิงก์ระบายความร้อน สำหรับเก็บระบบและโมเดล AI ครับท่าน",
                "description_th": "ไดรฟ์ NVMe SSD ความเร็วสูง พร้อมฮีตซิงก์ระบายความร้อน สำหรับเก็บระบบและโมเดล AI ครับท่าน",
                "specs": {"ความจุ": "4TB NVMe M.2", "ความเร็วอ่าน": "14,000 MB/s", "อินเทอร์เฟซ": "PCIe 5.0 x4"},
                "explode_vector": [0.4, 0.2, 1.45],
                "anchor": [0.25, 0.22, 0.1],
                "base_temp_c": 37,
                "load_temp_c": 51,
            },
            {
                "id": "psu_unit",
                "name": "1300W ATX 3.1 Titanium PSU",
                "thai_name": "พาวเวอร์ซัพพลาย 1300W 80+ Titanium",
                "category": "แหล่งจ่ายไฟ",
                "badge": "พาวเวอร์ 1300W",
                "aliases_th": ["พาวเวอร์", "พาวเวอร์ซัพพลาย", "เพาเวอร์", "แหล่งจ่ายไฟ", "psu"],
                "description_en": "แหล่งจ่ายไฟ 1300W มาตรฐาน ATX 3.1 จ่ายไฟ 12V-2x6 เสถียรให้ RTX 5090 และระบบทั้งหมดครับท่าน",
                "description_th": "แหล่งจ่ายไฟ 1300W มาตรฐาน ATX 3.1 จ่ายไฟ 12V-2x6 เสถียรให้ RTX 5090 และระบบทั้งหมดครับท่าน",
                "specs": {"กำลังจ่ายไฟ": "1300W ต่อเนื่อง", "หัวต่อไฟ": "12V-2x6 คู่แท้", "ประสิทธิภาพ": "94% 80+ Titanium"},
                "explode_vector": [-1.2, -1.3, 0.6],
                "anchor": [-0.95, -0.9, 0.25],
                "base_temp_c": 38,
                "load_temp_c": 52,
            },
            {
                "id": "vrm_heatsink",
                "name": "Finned Aluminum VRM Thermal Armor",
                "thai_name": "ฮีตซิงก์ภาคจ่ายไฟ VRM Armor",
                "category": "ระบายความร้อนภาคจ่ายไฟ",
                "badge": "ซิงก์ภาคจ่ายไฟ",
                "aliases_th": ["ภาคจ่ายไฟ", "ฮีตซิงก์", "ซิงก์", "vrm"],
                "description_en": "แผงระบายความร้อนอลูมิเนียมพร้อมท่อทองแดงสำหรับภาคจ่ายไฟ CPU โดยเฉพาะครับท่าน",
                "description_th": "แผงระบายความร้อนอลูมิเนียมพร้อมท่อทองแดงสำหรับภาคจ่ายไฟ CPU โดยเฉพาะครับท่าน",
                "specs": {"เฟสจ่ายไฟ": "24 เฟสกำลังสูง", "แผ่นนำความร้อน": "12 W/mK", "โครงสร้าง": "อะลูมิเนียมกลึง CNC"},
                "explode_vector": [-1.35, 0.55, 0.9],
                "anchor": [-0.9, 0.65, 0.05],
                "base_temp_c": 41,
                "load_temp_c": 64,
            },
        ],
    },
    "jet_engine": {
        "id": "jet_engine",
        "title": "เครื่องยนต์เจ็ท · TF-02",
        "subtitle": "เครื่องยนต์เทอร์โบแฟนแรงขับสูง TF-02",
        "parts_count": 8,
        "primitives_count": 56,
        "idle_temps": {"cpu": 210, "gpu": 140, "coolant": 85, "ram": 120, "psu": 60, "vrm": 900},
        "power_temps": {"cpu": 1890, "gpu": 1120, "coolant": 620, "ram": 480, "psu": 110, "vrm": 1890},
        "build_steps": [
            "ยึดแท่นทดสอบโครงสร้างไทเทเนียม",
            "จัดแนวเพลาเทอร์ไบน์แกนกลาง",
            "ติดตั้งชุดอัดอากาศแรงดันต่ำ",
            "ประกอบชุดใบพัดอัดอากาศแรงดันสูง",
            "ติดตั้งห้องเผาไหม้หลัก",
            "สวมใบพัดกังหันเทอร์ไบน์แรงดันสูง",
            "ล็อกใบพัดดูดอากาศและกรวยหัวเครื่อง",
            "ปิดปลอกหุ้มเครื่องยนต์ TF-02",
        ],
        "components": [
            {
                "id": "intake_fan",
                "name": "Titanium Wide-Chord Intake Fan",
                "thai_name": "ใบพัดดูดอากาศไทเทเนียมด้านหน้า",
                "category": "ขั้นดูดอากาศเข้า",
                "badge": "ใบพัดดูดอากาศ",
                "aliases_th": ["ใบพัดหน้า", "ใบพัดดูดอากาศ", "พัดลมหน้า", "ใบพัดเจ็ท"],
                "description_en": "ชุดใบพัดหน้าขนาดใหญ่ 24 ใบ ดูดและอัดอากาศปริมาตรสูงเข้าสู่แกนเครื่องยนต์และท่อ Bypass ครับท่าน",
                "description_th": "ชุดใบพัดหน้าขนาดใหญ่ 24 ใบ ดูดและอัดอากาศปริมาตรสูงเข้าสู่แกนเครื่องยนต์และท่อ Bypass ครับท่าน",
                "specs": {"เส้นผ่านศูนย์กลาง": "2.45 เมตร", "ใบพัด": "ไทเทเนียมกลวง 24 ใบ", "อัตราบายพาส": "9.6:1"},
                "explode_vector": [-2.3, 0.0, 0.0],
                "anchor": [-1.45, 0.0, 0.0],
                "base_temp_c": 28,
                "load_temp_c": 65,
            },
            {
                "id": "nacelle_casing",
                "name": "TF-02 Composite Nacelle Cowling",
                "thai_name": "ปลอกหุ้มเครื่องยนต์ TF-02",
                "category": "โครงหุ้มแอโรไดนามิก",
                "badge": "ปลอกหุ้ม TF-02",
                "aliases_th": ["ปลอก", "ปลอกหุ้ม", "เปลือกเครื่อง", "ฝาครอบเจ็ท"],
                "description_en": "โครงปลอกคาร์บอน-ไทเทเนียมหุ้มภายนอก ช่วยลดเสียงและนำทิศทางลม Bypass ครับท่าน",
                "description_th": "โครงปลอกคาร์บอน-ไทเทเนียมหุ้มภายนอก ช่วยลดเสียงและนำทิศทางลม Bypass ครับท่าน",
                "specs": {"รหัสรุ่น": "TF-02", "วัสดุ": "คาร์บอนไฟเบอร์ + ไทเทเนียม", "แรงขับ": "340 กิโลนิวตัน"},
                "explode_vector": [0.0, 1.65, 1.3],
                "anchor": [-0.3, 0.85, 0.3],
                "base_temp_c": 45,
                "load_temp_c": 140,
            },
            {
                "id": "lpc_compressor",
                "name": "Low-Pressure Compressor (LPC)",
                "thai_name": "ชุดอัดอากาศแรงดันต่ำ (LPC)",
                "category": "ชุดอัดอากาศขั้นที่ 1",
                "badge": "อัดลมแรงดันต่ำ",
                "aliases_th": ["อัดลมแรงดันต่ำ", "อัดอากาศแรงดันต่ำ", "คอมเพรสเซอร์ต่ำ", "lpc"],
                "description_en": "ชุดใบพัดอัดอากาศขั้นต้น เพิ่มความหนาแน่นและความดันอากาศก่อนเข้าสู่แกนอัดแรงดันสูงครับท่าน",
                "description_th": "ชุดใบพัดอัดอากาศขั้นต้น เพิ่มความหนาแน่นและความดันอากาศก่อนเข้าสู่แกนอัดแรงดันสูงครับท่าน",
                "specs": {"จำนวนขั้น": "3 ขั้นแกนตรง", "อัตราส่วนความดัน": "4.2:1", "รอบหมุน": "3,400 RPM"},
                "explode_vector": [-1.25, 0.25, 0.2],
                "anchor": [-0.7, 0.0, 0.0],
                "base_temp_c": 95,
                "load_temp_c": 260,
            },
            {
                "id": "hpc_compressor",
                "name": "High-Pressure Compressor (HPC)",
                "thai_name": "ชุดอัดอากาศแรงดันสูง (HPC)",
                "category": "ชุดอัดอากาศขั้นที่ 2",
                "badge": "อัดลมแรงดันสูง",
                "aliases_th": ["อัดลมแรงดันสูง", "อัดอากาศแรงดันสูง", "คอมเพรสเซอร์สูง", "hpc"],
                "description_en": "ชุดอัดอากาศแรงดันสูง บีบอัดอากาศได้สูงถึง 38 เท่าที่อุณหภูมิกว่า 600°C ก่อนเข้าสู่ห้องเผาไหม้ครับท่าน",
                "description_th": "ชุดอัดอากาศแรงดันสูง บีบอัดอากาศได้สูงถึง 38 เท่าที่อุณหภูมิกว่า 600°C ก่อนเข้าสู่ห้องเผาไหม้ครับท่าน",
                "specs": {"จำนวนขั้น": "10 ขั้นแกนตรง", "อัตราส่วนการอัด": "38:1 รวม", "รอบหมุน": "12,800 RPM"},
                "explode_vector": [-0.4, 0.55, 0.55],
                "anchor": [-0.15, 0.15, 0.0],
                "base_temp_c": 210,
                "load_temp_c": 620,
            },
            {
                "id": "combustion_chamber",
                "name": "Annular Combustion Chamber",
                "thai_name": "ห้องเผาไหม้หลัก (Combustion Chamber)",
                "category": "ห้องเผาไหม้",
                "badge": "ห้องเผาไหม้ 1,890°",
                "aliases_th": ["ห้องเผาไหม้", "เผาไหม้", "ห้องจุดระเบิด", "เตาเผา"],
                "description_en": "เชื้อเพลิงถูกฉีดพ่นเข้ามาที่นี่และเผาไหม้ที่อุณหภูมิสูงเกือบ 2,000 องศาเซลเซียส (1,890°C) ครับท่าน",
                "description_th": "เชื้อเพลิงถูกฉีดพ่นเข้ามาที่นี่และเผาไหม้ที่อุณหภูมิสูงเกือบ 2,000 องศาเซลเซียส (1,890°C) ครับท่าน",
                "specs": {"อุณหภูมิสูงสุด": "1,890°C เปลวเพลิงหลัก", "หัวฉีดเชื้อเพลิง": "20 หัวฉีดละอองละเอียด", "ผนังทนความร้อน": "เซรามิกคอมโพสิต"},
                "explode_vector": [0.35, 0.9, 0.8],
                "anchor": [0.35, 0.1, 0.0],
                "base_temp_c": 850,
                "load_temp_c": 1890,
            },
            {
                "id": "hpt_turbine",
                "name": "High-Pressure Turbine Rotor",
                "thai_name": "กังหันเทอร์ไบน์แรงดันสูง (HPT)",
                "category": "กังหันขับเคลื่อน",
                "badge": "กังหันเทอร์ไบน์",
                "aliases_th": ["เทอร์ไบน์", "กังหัน", "กังหันเทอร์ไบน์", "hpt"],
                "description_en": "ใบพัดกังหันโลหะผสมผลึกเดี่ยว ดึงพลังงานจากแก๊สร้อนจัดไปขับเคลื่อนเพลาอัดอากาศครับท่าน",
                "description_th": "ใบพัดกังหันโลหะผสมผลึกเดี่ยว ดึงพลังงานจากแก๊สร้อนจัดไปขับเคลื่อนเพลาอัดอากาศครับท่าน",
                "specs": {"วัสดุ": "ซูเปอร์อัลลอยผลึกเดี่ยว", "ระบบหล่อเย็น": "ฟิล์มอากาศภายใน", "อุณหภูมิไอเสีย": "1,120°C"},
                "explode_vector": [1.2, 0.25, -0.3],
                "anchor": [0.95, 0.0, 0.0],
                "base_temp_c": 620,
                "load_temp_c": 1120,
            },
            {
                "id": "exhaust_nozzle",
                "name": "Core Exhaust & Thrust Nozzle",
                "thai_name": "ท่อขับไอพ่นท้ายเครื่องยนต์",
                "category": "ท่อขับแรงดันไอพ่น",
                "badge": "ท่อขับไอพ่น",
                "aliases_th": ["ท่อไอพ่น", "ท่อขับไอพ่น", "ไอเสีย", "ท้ายเครื่อง", "หัวฉีดไอพ่น"],
                "description_en": "กรวยรีดแก๊สไอเสียท้ายเครื่อง เร่งความเร็วไอพ่นเพื่อสร้างแรงขับสูงสุดครับท่าน",
                "description_th": "กรวยรีดแก๊สไอเสียท้ายเครื่อง เร่งความเร็วไอพ่นเพื่อสร้างแรงขับสูงสุดครับท่าน",
                "specs": {"ความเร็วแก๊สออก": "มัค 1.4 แกนไอพ่น", "กรวยแกนกลาง": "อินโคเนล 718", "ลดเสียง": "ขอบฟันปลา Chevron"},
                "explode_vector": [2.2, 0.0, 0.0],
                "anchor": [1.55, 0.0, 0.0],
                "base_temp_c": 410,
                "load_temp_c": 780,
            },
            {
                "id": "engine_stand",
                "name": "Reinforced Telemetry Engine Cradle",
                "thai_name": "แท่นยึดทดสอบและเซนเซอร์แรงขับ",
                "category": "โครงสร้างแท่นทดสอบ",
                "badge": "แท่นยึดทดสอบ",
                "aliases_th": ["แท่นยึด", "แท่นทดสอบ", "ขาตั้ง", "ฐานเครื่อง"],
                "description_en": "แท่นยึดเหล็กกล้าพร้อมเซนเซอร์วัดแรงขับและการสั่นสะเทือนขณะทดสอบครับท่าน",
                "description_th": "แท่นยึดเหล็กกล้าพร้อมเซนเซอร์วัดแรงขับและการสั่นสะเทือนขณะทดสอบครับท่าน",
                "specs": {"รับแรงขับสูงสุด": "500 กิโลนิวตัน", "โครงสร้าง": "เหล็กกล้าท่อเสริมแรง", "เซนเซอร์": "สเตรนเกจ 6 แกน"},
                "explode_vector": [0.0, -1.4, 0.0],
                "anchor": [0.0, -1.05, 0.0],
                "base_temp_c": 24,
                "load_temp_c": 45,
            },
        ],
    },
    "mark6_reactor": {
        "id": "mark6_reactor",
        "title": "เตาอาร์คธาตุใหม่ · MK VI",
        "subtitle": "เตาปฏิกรณ์อาร์คแกนสามเหลี่ยมธาตุสังเคราะห์ใหม่ (Iron Man 2 Lab Prototype)",
        "parts_count": 5,
        "primitives_count": 216,
        "idle_temps": {"cpu": 34, "gpu": 37, "coolant": 28, "ram": 32, "psu": 31, "vrm": 35},
        "power_temps": {"cpu": 96, "gpu": 118, "coolant": 44, "ram": 52, "psu": 78, "vrm": 108},
        "build_steps": [
            "ติดตั้งขาจับยึดทดลองและเซอร์โวปรับศูนย์",
            "ประกอบวงแหวนตัวเรือนโลหะเจาะช่องระบาย 3 มุม",
            "บรรจุห้องผลึกพลังงานสีน้ำเงินโคบอลต์",
            "ล็อกโครงเหล็กคางหมูยึดแกนทั้ง 3 ทิศทาง",
            "เดินเครื่องแกนสามเหลี่ยมธาตุสังเคราะห์ใหม่...",
        ],
        "components": [
            {
                "id": "new_element_triangle",
                "name": "New-Element Triangular Prism Core",
                "thai_name": "แกนสามเหลี่ยมธาตุสังเคราะห์ใหม่ (New Element Core)",
                "category": "เลเยอร์ที่ 5 · แกนสังเคราะห์พลังงาน",
                "badge": "L5 · แกนสามเหลี่ยมธาตุใหม่",
                "aliases_th": ["แกนสามเหลี่ยม", "ธาตุใหม่", "แกนธาตุใหม่", "สามเหลี่ยม"],
                "description_en": "แกนพลังงานทรงสามเหลี่ยมหัวคว่ำที่สังเคราะห์ด้วยเครื่องเร่งอนุภาค ให้แสงสีขาว-ฟ้าความเข้มสูงไร้สารพิษครับท่าน",
                "description_th": "แกนพลังงานทรงสามเหลี่ยมหัวคว่ำที่สังเคราะห์ด้วยเครื่องเร่งอนุภาค ให้แสงสีขาว-ฟ้าความเข้มสูงไร้สารพิษครับท่าน",
                "specs": {"โครงผลึก": "ธาตุสังเคราะห์ใหม่ (Vibranium Lattice)", "กำลังผลิต": "10 จิกะจูล / วินาที", "มลพิษโลหะหนัก": "0% (ทดแทนพัลเลเดียม)"},
                "explode_vector": [0.0, 0.0, 1.68],
                "anchor": [0.0, 0.0, 0.15],
                "base_temp_c": 34,
                "load_temp_c": 96,
            },
            {
                "id": "trapezoid_bridges",
                "name": "Tri-Radial Trapezoidal Steel Clamps",
                "thai_name": "โครงเหล็กคางหมูยึดแกน 3 ทิศทาง",
                "category": "เลเยอร์ที่ 4 · โครงยึดแกนกลาง",
                "badge": "L4 · โครงเหล็กคางหมู 3 แกน",
                "aliases_th": ["โครงเหล็กคางหมู", "โครงยึดแกน", "ขายึดสามเหลี่ยม", "กรอบคางหมู"],
                "description_en": "โครงโลหะปัดเสี้ยนทรงสี่เหลี่ยมคางหมูเจาะช่องหน้าต่าง 3 ตำแหน่ง (12, 4 และ 8 นาฬิกา) ยึดแกนสามเหลี่ยมและรางนำมุมทั้ง 3 ครับท่าน",
                "description_th": "โครงโลหะปัดเสี้ยนทรงสี่เหลี่ยมคางหมูเจาะช่องหน้าต่าง 3 ตำแหน่ง (12, 4 และ 8 นาฬิกา) ยึดแกนสามเหลี่ยมและรางนำมุมทั้ง 3 ครับท่าน",
                "specs": {"วัสดุ": "ไทเทเนียม-สแตนเลสปัดเสี้ยน", "การจัดวาง": "สมมาตร 120° (3 ชุด)", "รางนำมุม": "3 รางประคองยอดสามเหลี่ยม"},
                "explode_vector": [0.0, 0.0, 0.88],
                "anchor": [0.0, 0.0, 0.05],
                "base_temp_c": 32,
                "load_temp_c": 74,
            },
            {
                "id": "blue_chamber",
                "name": "Cobalt-Sapphire Refractive Ion Chamber",
                "thai_name": "ห้องผลึกหักเหพลาสมาสีน้ำเงินเข้ม",
                "category": "เลเยอร์ที่ 3 · ห้องกักเก็บไอออน",
                "badge": "L3 · ห้องผลึกสีน้ำเงิน",
                "aliases_th": ["ห้องผลึก", "ห้องผลึกสีน้ำเงิน", "กระจกสีน้ำเงิน", "ห้องไอออน"],
                "description_en": "ชั้นผลึกโปร่งแสงสีน้ำเงินโคบอลต์ล้อมรอบแกนสามเหลี่ยม ทำหน้าที่รวมลำแสงพลาสมาและดูดซับรังสีส่วนเกินครับท่าน",
                "description_th": "ชั้นผลึกโปร่งแสงสีน้ำเงินโคบอลต์ล้อมรอบแกนสามเหลี่ยม ทำหน้าที่รวมลำแสงพลาสมาและดูดซับรังสีส่วนเกินครับท่าน",
                "specs": {"ดัชนีหักเห": "2.42 โคบอลต์ควอตซ์", "การป้องกันรังสี": "ดูดซับอนุภาค 99.98%", "สีเรืองแสง": "Cherenkov Deep Blue"},
                "explode_vector": [0.0, 0.0, 0.06],
                "anchor": [0.0, 0.0, 0.0],
                "base_temp_c": 35,
                "load_temp_c": 88,
            },
            {
                "id": "outer_bezel",
                "name": "Slotted Gunmetal Containment Bezel",
                "thai_name": "ตัวเรือนขอบโลหะรมดำเจาะช่องระบาย 3 มุม",
                "category": "เลเยอร์ที่ 2 · ตัวเรือนหลัก",
                "badge": "L2 · ขอบโลหะเจาะช่อง 3 มุม",
                "aliases_th": ["ขอบโลหะ", "ตัวเรือนขอบโลหะ", "กรอบนอก", "สลักล็อก"],
                "description_en": "กรอบตัวเรือนโลหะรมดำกลึง CNC เจาะร่องโค้ง 3 ช่องบนหน้าแปลน พร้อมหูล็อกเดือยด้านข้างสำหรับสวมเข้าเกราะอก Mark VI ครับท่าน",
                "description_th": "กรอบตัวเรือนโลหะรมดำกลึง CNC เจาะร่องโค้ง 3 ช่องบนหน้าแปลน พร้อมหูล็อกเดือยด้านข้างสำหรับสวมเข้าเกราะอก Mark VI ครับท่าน",
                "specs": {"โครงสร้าง": "ไทเทเนียมรมดำกลึง CNC", "ช่องระบายหน้าแปลน": "3 ร่องโค้งสมมาตร", "สลักล็อกข้าง": "เดือยล็อกเกราะ Mark VI"},
                "explode_vector": [0.0, 0.0, -0.78],
                "anchor": [0.0, 0.0, -0.05],
                "base_temp_c": 28,
                "load_temp_c": 44,
            },
            {
                "id": "lab_clamp_stand",
                "name": "Motorized Lab Alignment Vice & Actuator",
                "thai_name": "ขาจับยึดทดลองและกระบอกเซอร์โวปรับศูนย์",
                "category": "เลเยอร์ที่ 1 · แท่นยึดห้องทดลอง",
                "badge": "L1 · ขาจับยึดห้องทดลอง",
                "aliases_th": ["ขาจับ", "ขาจับยึด", "แท่นยึดเตา", "ขาตั้งห้องทดลอง"],
                "description_en": "ชุดปากกาจับชิ้นงานในห้องแล็บพร้อมกระบอกไมโครมิเตอร์โครเมียมและเซนเซอร์วัดความเสถียรขณะทดสอบธาตุใหม่ครับท่าน",
                "description_th": "ชุดปากกาจับชิ้นงานในห้องแล็บพร้อมกระบอกไมโครมิเตอร์โครเมียมและเซนเซอร์วัดความเสถียรขณะทดสอบธาตุใหม่ครับท่าน",
                "specs": {"หัวปรับศูนย์": "ไมโครมิเตอร์โครเมียมหมุนละเอียด", "เซนเซอร์ข้าง": "ออปติคัลเทเลเมทรี", "โครงขาตั้ง": "เหล็กกล้ารับแรงสั่นสะเทือน"},
                "explode_vector": [0.0, 1.15, -1.62],
                "anchor": [0.0, -0.65, -0.1],
                "base_temp_c": 26,
                "load_temp_c": 38,
            },
        ],
    },
    "cave_reactor": {
        "id": "cave_reactor",
        "title": "เตาอาร์ครุ่นถ้ำ · MK I",
        "subtitle": "เตาปฏิกรณ์พัลเลเดียมขดลวดทองแดงพันมือ (Cave-Built Mark I · Proof That Tony Stark Has A Heart)",
        "parts_count": 5,
        "primitives_count": 324,
        "idle_temps": {"cpu": 41, "gpu": 46, "coolant": 34, "ram": 39, "psu": 38, "vrm": 44},
        "power_temps": {"cpu": 112, "gpu": 134, "coolant": 68, "ram": 74, "psu": 92, "vrm": 124},
        "build_steps": [
            "กลึงปลอกเหล็กจากชิ้นส่วนขีปนาวุธ Jericho",
            "หล่อวงแหวนแก้วใสกักเก็บพลาสมาไอออน",
            "พันขดลวดทองแดงด้วยมือ 10 ชุด (180 รอบ)",
            "บัดกรีตะแกรงทองเหลืองและบรรจุแกนพัลเลเดียม 1.6 กรัม",
            "เดินสายไฟถักเข้าฐานแม่เหล็กไฟฟ้ากันสะเก็ดระเบิด...",
        ],
        "components": [
            {
                "id": "palladium_core",
                "name": "Palladium-103 Central Anode & Brass Mesh Cup",
                "thai_name": "แกนพัลเลเดียมและถ้วยตะแกรงทองเหลืองตรงกลาง",
                "category": "เลเยอร์ที่ 5 · แกนปฏิกิริยาพัลเลเดียม",
                "badge": "L5 · แกนพัลเลเดียมทองเหลือง",
                "aliases_th": ["แกนพัลเลเดียม", "พัลเลเดียม", "ตะแกรงทองเหลือง", "ถ้วยทองเหลือง"],
                "description_en": "ถ้วยแคโทดทองเหลืองเจาะรูระบายพร้อมเข็มอิเล็กโทรด 12 ขั้ว บรรจุพัลเลเดียม 1.6 กรัมที่สกัดจากขีปนาวุธในถ้ำครับท่าน",
                "description_th": "ถ้วยแคโทดทองเหลืองเจาะรูระบายพร้อมเข็มอิเล็กโทรด 12 ขั้ว บรรจุพัลเลเดียม 1.6 กรัมที่สกัดจากขีปนาวุธในถ้ำครับท่าน",
                "specs": {"เชื้อเพลิง": "พัลเลเดียม (Pd) 1.6 กรัม", "กำลังผลิต": "3 จิกะจูล / วินาที", "ขั้วอิเล็กโทรด": "เข็มทองเหลืองบัดกรีมือ 12 ขั้ว"},
                "explode_vector": [0.0, 0.0, 1.68],
                "anchor": [0.0, 0.0, 0.15],
                "base_temp_c": 41,
                "load_temp_c": 112,
            },
            {
                "id": "handwound_coils",
                "name": "10 Hand-Wound Copper Solenoid Bundles",
                "thai_name": "ชุดขดลวดทองแดงพันมือ 10 แกนและสายจัมเปอร์",
                "category": "เลเยอร์ที่ 4 · ขดลวดพันมือ",
                "badge": "L4 · ขดลวดทองแดงพันมือ 10 แกน",
                "aliases_th": ["ขดลวดทองแดง", "ขดลวดพันมือ", "ขดลวด 10 แกน", "ทองแดงพันมือ"],
                "description_en": "ลวดทองแดงเปลือยพันมืออย่างหนา 10 ชุด (180 รอบพัน) พร้อมสายทองแดงถักพ่วงข้ามแต่ละแกนและรอยบัดกรีตะกั่วดิบครับท่าน",
                "description_th": "ลวดทองแดงเปลือยพันมืออย่างหนา 10 ชุด (180 รอบพัน) พร้อมสายทองแดงถักพ่วงข้ามแต่ละแกนและรอยบัดกรีตะกั่วดิบครับท่าน",
                "specs": {"จำนวนขดลวด": "10 มัด (180 รอบลวดทองแดง)", "สายพ่วง": "สายทองแดงเปลือยบัดกรีตะกั่ว", "การประกอบ": "พันมือในถ้ำอัฟกานิสถาน"},
                "explode_vector": [0.0, 0.0, 0.88],
                "anchor": [0.0, 0.0, 0.08],
                "base_temp_c": 46,
                "load_temp_c": 134,
            },
            {
                "id": "perspex_plasma_ring",
                "name": "Perspex Ionization Plasma Ring",
                "thai_name": "ท่อแก้วพลาสมาเรืองแสงสีฟ้า-ขาว",
                "category": "เลเยอร์ที่ 3 · วงแหวนไอออนพลาสมา",
                "badge": "L3 · ท่อแก้วพลาสมาสีฟ้า",
                "aliases_th": ["ท่อแก้วพลาสมา", "วงแหวนพลาสมา", "แก้วเรืองแสง"],
                "description_en": "วงแหวนแก้วใสทนความร้อนที่ส่องแสงสีฟ้า-ขาวจากอนุภาคไอออนวิ่งวนผ่านขดลวดทองแดงทั้ง 10 ชุดครับท่าน",
                "description_th": "วงแหวนแก้วใสทนความร้อนที่ส่องแสงสีฟ้า-ขาวจากอนุภาคไอออนวิ่งวนผ่านขดลวดทองแดงทั้ง 10 ชุดครับท่าน",
                "specs": {"ตัวกลาง": "ควอตซ์-เพอร์สเปกซ์ทนความร้อน", "การเรืองแสง": "Cherenkov Ionized Glow", "แรงดันภายใน": "4.8 บาร์"},
                "explode_vector": [0.0, 0.0, 0.05],
                "anchor": [0.0, 0.0, 0.0],
                "base_temp_c": 39,
                "load_temp_c": 98,
            },
            {
                "id": "scrap_housing",
                "name": "Jericho Missile-Scrap Machined Iron Casing",
                "thai_name": "ตัวเรือนเหล็กกลึงจากชิ้นส่วนขีปนาวุธในถ้ำ",
                "category": "เลเยอร์ที่ 2 · ตัวเรือนเหล็กดัดแปลง",
                "badge": "L2 · ตัวเรือนเหล็กขีปนาวุธ",
                "aliases_th": ["ตัวเรือนเหล็ก", "ปลอกเหล็ก", "ชิ้นส่วนขีปนาวุธ", "ฐานเหล็กในถ้ำ"],
                "description_en": "กระบอกเหล็กกล้าผิวหยาบดัดแปลงจากปลอกขีปนาวุธ Jericho เซาะร่องรับขดลวด 10 ช่อง พร้อมน็อตหกเหลี่ยมและรูระบายความร้อนรอบข้างครับท่าน",
                "description_th": "กระบอกเหล็กกล้าผิวหยาบดัดแปลงจากปลอกขีปนาวุธ Jericho เซาะร่องรับขดลวด 10 ช่อง พร้อมน็อตหกเหลี่ยมและรูระบายความร้อนรอบข้างครับท่าน",
                "specs": {"วัสดุต้นทาง": "ปลอกเหล็กขีปนาวุธ Jericho", "ผิวโลหะ": "เหล็กกลึงมือรมดำผิวด้าน", "จุดยึด": "สกรูหัวหกเหลี่ยม 10 จุด"},
                "explode_vector": [0.0, 0.0, -0.78],
                "anchor": [0.0, 0.0, -0.06],
                "base_temp_c": 34,
                "load_temp_c": 68,
            },
            {
                "id": "harness_wires",
                "name": "Electromagnet Baseplate & Cloth-Braided Leads",
                "thai_name": "ฐานแม่เหล็กไฟฟ้ากันสะเก็ดระเบิดและสายไฟถัก",
                "category": "เลเยอร์ที่ 1 · ฐานแม่เหล็กและสายไฟ",
                "badge": "L1 · ฐานแม่เหล็กและสายไฟถัก",
                "aliases_th": ["สายไฟถัก", "ฐานแม่เหล็ก", "แม่เหล็กกันสะเก็ด", "ขั้วสายไฟ"],
                "description_en": "ขดแม่เหล็กไฟฟ้าด้านหลังที่ Yinsen ติดตั้งเพื่อดูดสะเก็ดระเบิดไม่ให้เข้าสู่หัวใจ พร้อมขั้วทองเหลืองและสายไฟหุ้มผ้าถักสีแดง-ดำครับท่าน",
                "description_th": "ขดแม่เหล็กไฟฟ้าด้านหลังที่ Yinsen ติดตั้งเพื่อดูดสะเก็ดระเบิดไม่ให้เข้าสู่หัวใจ พร้อมขั้วทองเหลืองและสายไฟหุ้มผ้าถักสีแดง-ดำครับท่าน",
                "specs": {"หน้าที่หลัก": "สนามแม่เหล็กกั้นสะเก็ดระเบิด + จ่ายไฟชุดเกราะ", "สายนำไฟฟ้า": "สายหุ้มฉนวนผ้าถักคู่ (บวก/ลบ)", "จารึกประวัติศาสตร์": "PROOF THAT TONY STARK HAS A HEART"},
                "explode_vector": [0.0, 0.0, -1.62],
                "anchor": [0.0, 0.0, -0.18],
                "base_temp_c": 38,
                "load_temp_c": 92,
            },
        ],
    },
}


class Hologram3DStudioManager:
    """
    Encapsulated 3D Hologram & CAD Engineering Studio Subsystem for J.A.R.V.I.S.
    Follows the J.A.R.V.I.S. Modular Subsystem Lifecycle Protocol.
    """

    def __init__(self, core_ref: Optional[Any] = None):
        self.core = core_ref
        self.is_active: bool = False
        self._lock = threading.RLock()
        self._config: Dict[str, Any] = {}
        self._custom_models: Dict[str, Dict[str, Any]] = {}
        self._state: Dict[str, Any] = {
            "active_model": "gaming_pc",
            "mode": "overview",
            "exploded": False,
            "power_level": 35,
            "airflow_active": False,
            "heat_active": False,
            "xray_active": False,
            "gesture_active": True,
            "selected_component": None,
            "cpu_temp_c": 36,
            "gpu_temp_c": 42,
            "coolant_temp_c": 31,
            "ram_temp_c": 35,
            "psu_temp_c": 38,
            "vrm_temp_c": 41,
            "last_reply": "ห้องปฏิบัติการโฮโลแกรม 3 มิติพร้อมใช้งานแล้วครับท่าน",
            "last_reply_th": "ห้องปฏิบัติการโฮโลแกรม 3 มิติพร้อมใช้งานแล้วครับท่าน",
            "center_badge": "สร้างในรูปแบบ 3 มิติ",
            "subtitle_words": [],
            "updated_ts": time.time(),
            "history": [],
        }

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        try:
            self._config = config or {}
            self.is_active = True
            logger.info("[HOLOGRAM_3D_STUDIO] Initialized successfully.")
            return True
        except Exception as exc:
            logger.error(f"[HOLOGRAM_3D_STUDIO] Failed to initialize: {exc}", exc_info=True)
            self.is_active = False
            return False

    def _get_model_spec(self, model_id: str) -> Dict[str, Any]:
        return self._custom_models.get(model_id) or MODELS_CATALOG.get(model_id) or MODELS_CATALOG["gaming_pc"]

    def _sync_temps_from_model(self) -> None:
        spec = self._get_model_spec(self._state["active_model"])
        high_load = (
            self._state["power_level"] >= 85
            or self._state["mode"] in ("full_power", "airflow")
            or self._state["heat_active"]
        )
        temps = spec["power_temps"] if high_load else spec["idle_temps"]
        self._state["cpu_temp_c"] = temps["cpu"]
        self._state["gpu_temp_c"] = temps["gpu"]
        self._state["coolant_temp_c"] = temps["coolant"]
        self._state["ram_temp_c"] = temps["ram"]
        self._state["psu_temp_c"] = temps["psu"]
        self._state["vrm_temp_c"] = temps["vrm"]

    def _record_event(self, command: str, reply: str) -> None:
        entry = {
            "ts": time.strftime("%H:%M:%S"),
            "command": command,
            "reply": reply,
            "model": self._state["active_model"],
            "mode": self._state["mode"],
        }
        self._state["history"].insert(0, entry)
        self._state["history"] = self._state["history"][:25]
        self._state["updated_ts"] = time.time()

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            model_id = self._state["active_model"]
            spec = self._get_model_spec(model_id)
            sel_id = self._state["selected_component"]
            sel_comp = next((c for c in spec["components"] if c["id"] == sel_id), None)
            catalog_list = [
                {"id": k, "title": v["title"], "subtitle": v["subtitle"], "parts_count": v["parts_count"]}
                for k, v in {**MODELS_CATALOG, **self._custom_models}.items()
            ]
            return {
                **self._state,
                "model_spec": spec,
                "selected_component_data": sel_comp,
                "build_steps": spec.get("build_steps", []),
                "catalog": catalog_list,
            }

    def build_custom_model(self, prompt: str) -> Dict[str, Any]:
        """สร้างแบบจำลอง 3 มิติแบบแยกชิ้นส่วนจากคำสั่งภาษาไทยหรือคำอธิบายของผู้ใช้"""
        clean = (prompt or "ต้นแบบโฮโลแกรม 3 มิติ").strip()
        ascii_slug = re.sub(r"[^a-z0-9]+", "_", clean.lower()).strip("_")[:20]
        slug = f"custom_{ascii_slug or abs(hash(clean)) % 100000}"

        lower = clean.lower()
        if any(k in lower for k in ("โดรน", "อากาศยาน", "ใบพัด", "drone", "quad", "uav")):
            comps = [
                ("core_frame", "โครงสร้างหลักคาร์บอนไฟเบอร์", "โครงสร้างหลักคาร์บอนไฟเบอร์", "box", [1.4, 0.16, 1.4], [0, 0, 0], [0, 0.5, 0], 0x22303c),
                ("flight_ctrl", "กล่องสมองกลควบคุมการบิน", "กล่องสมองกลควบคุมการบิน", "box", [0.45, 0.14, 0.45], [0, 0.18, 0], [0, 1.1, 0], 0x00e5ff),
                ("rotor_fl", "ใบพัดหน้าซ้าย", "มอเตอร์และใบพัดหน้าซ้าย", "cylinder", [0.42, 0.08, 0.42], [-0.75, 0.16, 0.75], [-1.3, 0.4, 1.2], 0x38bdf8),
                ("rotor_fr", "ใบพัดหน้าขวา", "มอเตอร์และใบพัดหน้าขวา", "cylinder", [0.42, 0.08, 0.42], [0.75, 0.16, 0.75], [1.3, 0.4, 1.2], 0x38bdf8),
                ("rotor_rl", "ใบพัดหลังซ้าย", "มอเตอร์และใบพัดหลังซ้าย", "cylinder", [0.42, 0.08, 0.42], [-0.75, 0.16, -0.75], [-1.3, 0.4, -1.2], 0x38bdf8),
                ("rotor_rr", "ใบพัดหลังขวา", "มอเตอร์และใบพัดหลังขวา", "cylinder", [0.42, 0.08, 0.42], [0.75, 0.16, -0.75], [1.3, 0.4, -1.2], 0x38bdf8),
                ("lidar_pod", "กล้องและ LiDAR", "เซ็นเซอร์กล้องและ LiDAR", "sphere", [0.22, 0.22, 0.22], [0, -0.22, 0.4], [0, -1.0, 1.1], 0xf59e0b),
            ]
        elif any(k in lower for k in ("แขนกล", "หุ่นยนต์", "เซอร์โว", "robot", "arm", "servo")):
            comps = [
                ("base_turret", "ฐานหมุน 360 องศา", "ฐานหมุน 360 องศา", "cylinder", [0.7, 0.35, 0.7], [0, -0.75, 0], [0, -1.2, 0], 0x334155),
                ("lower_boom", "แขนท่อนล่างรับแรงบิด", "แขนท่อนล่างรับแรงบิด", "box", [0.28, 0.95, 0.28], [0, -0.1, 0], [-1.1, 0.1, 0.5], 0x0ea5e9),
                ("elbow_joint", "ข้อต่อศอกความแม่นยำ", "ข้อต่อศอกความละเอียดสูง", "torus", [0.25, 0.09, 0.25], [0, 0.45, 0], [0, 0.8, 0.9], 0xf59e0b),
                ("upper_arm", "แขนท่อนปลายข้อมือกล", "แขนท่อนปลายข้อมือกล", "box", [0.22, 0.8, 0.22], [0.35, 0.78, 0], [1.2, 0.7, 0.4], 0x38bdf8),
                ("gripper_claw", "หัวคีบแม่เหล็ก", "หัวคีบแม่เหล็กความแม่นยำ", "cone", [0.26, 0.38, 0.26], [0.78, 0.9, 0], [1.6, 0.6, 0.8], 0x10b981),
            ]
        else:
            comps = [
                ("base_plate", "ฐานโครงสร้างหลัก", "ฐานโครงสร้างหลัก", "box", [1.5, 0.18, 1.1], [0, -0.6, 0], [0, -1.1, 0], 0x1e293b),
                ("main_chassis", "ตัวเรือนหลักอะลูมิเนียม", "ตัวเรือนหลักอะลูมิเนียม", "box", [1.2, 0.75, 0.85], [0, 0.0, 0], [0, 0.0, -0.9], 0x334155),
                ("energy_ring", "วงแหวนพลังงานแม่เหล็ก", "วงแหวนพลังงานและแม่เหล็ก", "torus", [0.48, 0.08, 0.48], [0, 0.12, 0.46], [0, 0.35, 1.5], 0x00ff9d),
                ("cooling_fin", "ครีบระบายความร้อน", "ครีบระบายความร้อนความหนาแน่นสูง", "cylinder", [0.36, 0.65, 0.36], [0.85, 0.1, 0], [1.5, 0.4, 0.4], 0x38bdf8),
                ("telemetry_core", "โมดูลเซนเซอร์และกล้อง", "โมดูลเซนเซอร์และประมวลผล", "sphere", [0.28, 0.28, 0.28], [0, 0.68, 0.15], [0, 1.35, 0.7], 0xf59e0b),
            ]

        shape_th_map = {
            "box": "กล่องโครงสร้าง",
            "cylinder": "ทรงกระบอก",
            "torus": "วงแหวน",
            "sphere": "ทรงกลม",
            "cone": "กรวย",
        }
        formatted_components = []
        for idx, (cid, badge_th, th_name, shape, size, pos, exp_vec, color_hex) in enumerate(comps):
            formatted_components.append(
                {
                    "id": cid,
                    "name": th_name,
                    "thai_name": th_name,
                    "category": f"ชิ้นส่วนที่ {idx + 1}",
                    "badge": badge_th[:20],
                    "aliases_th": [badge_th, th_name],
                    "description_en": f"สร้างโมเดล 3 มิติสำหรับ '{clean}': ชิ้นส่วน {th_name} พร้อมพิกัดประกอบครบถ้วนครับท่าน",
                    "description_th": f"สร้างโมเดล 3 มิติสำหรับ '{clean}': ชิ้นส่วน {th_name} พร้อมพิกัดประกอบครบถ้วนครับท่าน",
                    "specs": {"รูปทรง": shape_th_map.get(shape, shape), "ต้นแบบ": clean[:24], "สถานะ": "สร้างในรูปแบบ 3 มิติ"},
                    "explode_vector": exp_vec,
                    "anchor": pos,
                    "base_temp_c": 32 + idx * 3,
                    "load_temp_c": 54 + idx * 6,
                    "primitive": {"shape": shape, "size": size, "pos": pos, "color": color_hex},
                }
            )

        spec = {
            "id": slug,
            "title": f"โมเดล 3 มิติ · {clean[:18]}",
            "subtitle": f"สร้างแบบจำลอง 3 มิติจากคำสั่ง: {clean}",
            "is_custom": True,
            "parts_count": len(formatted_components),
            "primitives_count": len(formatted_components) * 4,
            "idle_temps": {"cpu": 35, "gpu": 39, "coolant": 29, "ram": 34, "psu": 36, "vrm": 40},
            "power_temps": {"cpu": 68, "gpu": 72, "coolant": 44, "ram": 46, "psu": 51, "vrm": 61},
            "build_steps": [f"สังเคราะห์ชิ้นส่วน: {c['thai_name']}" for c in formatted_components] + ["กำลังเปิดระบบ..."],
            "components": formatted_components,
        }

        reply_th = f"สร้างแบบจำลอง 3 มิติ '{clean}' จำนวน {len(formatted_components)} ชิ้นส่วนเสร็จสมบูรณ์แล้วครับท่าน"
        with self._lock:
            self._custom_models[slug] = spec
            self._state["active_model"] = slug
            self._state["mode"] = "build"
            self._state["exploded"] = False
            self._state["xray_active"] = False
            self._state["airflow_active"] = False
            self._state["heat_active"] = False
            self._state["power_level"] = 35
            self._state["selected_component"] = formatted_components[0]["id"]
            self._state["center_badge"] = "สร้างในรูปแบบ 3 มิติ"
            self._state["last_reply"] = reply_th
            self._state["last_reply_th"] = reply_th
            self._sync_temps_from_model()
            self._record_event(f"สร้าง:{clean}", reply_th)

        return {"status": "ok", "reply": reply_th, "reply_th": reply_th, "state": self.get_state()}

    def process_command(self, command: str, model_id: Optional[str] = None) -> Dict[str, Any]:
        """รับคำสั่งภาษาไทย (และคำเทคนิคเสริม) เพื่อควบคุมห้องโฮโลแกรม 3 มิติ"""
        raw = (command or "").strip()
        lower = raw.lower()

        with self._lock:
            if model_id and (model_id in MODELS_CATALOG or model_id in self._custom_models):
                self._state["active_model"] = model_id

            reply_th = "ดำเนินการปรับสถานะโฮโลแกรม 3 มิติเรียบร้อยครับท่าน"

            all_models = {**MODELS_CATALOG, **self._custom_models}
            ordered_keys = [self._state["active_model"]] + [
                k for k in all_models.keys() if k != self._state["active_model"]
            ]

            # 0. จับคู่ ID ชิ้นส่วนโดยตรงก่อน (จากการคลิกบนโมเดล 3 มิติหรือรายการชิ้นส่วน)
            exact_comp = None
            exact_model = self._state["active_model"]
            for cid_key in ordered_keys:
                cspec = all_models.get(cid_key)
                if not cspec:
                    continue
                for comp in cspec["components"]:
                    if comp["id"] == lower:
                        exact_comp = comp
                        exact_model = cid_key
                        break
                if exact_comp:
                    break

            if exact_comp:
                self._state["active_model"] = exact_model
                self._state["selected_component"] = exact_comp["id"]
                self._state["mode"] = "inspect"
                if exact_comp["id"] == "gpu_rtx5090":
                    self._state["xray_active"] = True
                    self._state["heat_active"] = True
                    self._state["center_badge"] = "การ์ดจอ RTX 5090"
                elif exact_comp["id"] == "combustion_chamber":
                    self._state["exploded"] = True
                    self._state["xray_active"] = True
                    self._state["heat_active"] = True
                    self._state["power_level"] = 100
                    self._state["center_badge"] = "ห้องเผาไหม้ 1,890°C"
                else:
                    self._state["center_badge"] = exact_comp["badge"]
                reply_th = exact_comp["description_th"]

            # 1. แยกชิ้นส่วน (Exploded View)
            elif any(
                k in lower
                for k in (
                    "แยกชิ้นส่วน",
                    "แยกชิ้น",
                    "ดึงแยกออก",
                    "แยกออก",
                    "ถอดประกอบ",
                    "ชำแหละ",
                    "กระจายชิ้น",
                    "กระจายออก",
                    "ระเบิดชิ้นส่วน",
                    "ถอดออก",
                    "pull it apart",
                    "pull apart",
                    "explode",
                    "disassemble",
                )
            ):
                self._state["exploded"] = True
                # สำหรับเตาปฏิกรณ์ทั้ง 2 รุ่น คงเฉดเดอร์ PBR ระดับ Blender ไว้ขณะแยกชั้นแนวตั้ง (เปิดเอ็กซเรย์แยกต่างหากได้)
                is_reactor = self._state["active_model"] in ("mark6_reactor", "cave_reactor")
                self._state["xray_active"] = False if is_reactor else True
                self._state["mode"] = "exploded"
                self._state["center_badge"] = "แยกเลเยอร์แนวตั้ง 3 มิติ" if is_reactor else "แยกชิ้นส่วน 3 มิติ"
                reply_th = (
                    "กำลังแยกโครงสร้างเตาปฏิกรณ์ขึ้นเรียงเป็นเลเยอร์แนวตั้ง 5 ชั้นครับท่าน"
                    if is_reactor
                    else "กำลังแยกชิ้นส่วนโครงสร้าง 3 มิติออกแสดงทีละชั้นครับท่าน"
                )

            # 2. ประกอบกลับ / รีเซ็ต (Assemble / Reset)
            elif any(
                k in lower
                for k in (
                    "ประกอบกลับ",
                    "ประกอบคืน",
                    "ประกอบเข้าที่",
                    "รวมร่าง",
                    "รวมกลับ",
                    "รีเซ็ต",
                    "กลับค่าเดิม",
                    "สภาพเดิม",
                    "ปิดโหมดแยก",
                    "assemble",
                    "put it back",
                    "collapse",
                    "reset",
                )
            ):
                self._state["exploded"] = False
                self._state["xray_active"] = False
                self._state["airflow_active"] = False
                self._state["heat_active"] = False
                self._state["power_level"] = 35
                self._state["mode"] = "overview"
                self._state["selected_component"] = None
                self._state["center_badge"] = "สร้างในรูปแบบ 3 มิติ"
                reply_th = "ประกอบชิ้นส่วนกลับสู่สภาพสมบูรณ์เรียบร้อยครับท่าน"

            # 3. เดินเครื่องเต็มกำลัง 100% (Full Power)
            elif any(
                k in lower
                for k in (
                    "เต็มกำลัง",
                    "กำลังสูงสุด",
                    "เร่งเครื่อง",
                    "เร่งเต็มที่",
                    "เปิดเต็มกำลัง",
                    "เดินเครื่องเต็มที่",
                    "ทดสอบโหลดหนัก",
                    "ฟูลพาวเวอร์",
                    "ร้อยเปอร์เซ็นต์",
                    "100%",
                    "full power",
                    "max power",
                    "stress test",
                )
            ):
                self._state["power_level"] = 100
                self._state["mode"] = "full_power"
                self._state["heat_active"] = True
                self._state["center_badge"] = "เร่งกำลังสูงสุด 100%"
                reply_th = "เดินเครื่องเต็มกำลัง 100% พร้อมจำลองโหลดความร้อนแล้วครับท่าน"

            # 4. ดูทิศทางลมและความร้อน (Airflow & Heat)
            elif any(
                k in lower
                for k in (
                    "ดูทิศทางลม",
                    "แสดงทิศทางลม",
                    "ทิศทางลม",
                    "การไหลของลม",
                    "ทางลม",
                    "ลมไหล",
                    "โชว์ลม",
                    "ดูความร้อน",
                    "แผนที่ความร้อน",
                    "โหมดความร้อน",
                    "จุดความร้อน",
                    "airflow",
                    "show me the airflow",
                    "thermal",
                )
            ) or (
                any(k in lower for k in ("ความร้อน", "heat"))
                and not any(k in lower for k in ("หม้อน้ำ", "วงแหวน", "ครีบ", "ชุดระบาย", "ซิงก์", "ฮีตซิงก์"))
            ):
                self._state["mode"] = "airflow"
                self._state["airflow_active"] = True
                self._state["heat_active"] = True
                self._state["power_level"] = 100
                self._state["center_badge"] = "ทิศทางลมและความร้อน"
                reply_th = "แสดงเส้นทางลมเย็นและจุดสะสมความร้อนภายในแบบเรียลไทม์ครับท่าน"

            # 5. โฟกัสการ์ดจอ RTX 5090
            elif any(
                k in lower
                for k in (
                    "ดูการ์ดจอ",
                    "การ์ดจอนี้คืออะไร",
                    "การ์ดจอ",
                    "โฟกัสการ์ดจอ",
                    "จีพียู",
                    "อาร์ทีเอ็กซ์",
                    "rtx 5090",
                    "rtx5090",
                    "graphics card",
                    "graphic card",
                    "gpu",
                )
            ):
                self._state["active_model"] = "gaming_pc"
                self._state["selected_component"] = "gpu_rtx5090"
                self._state["xray_active"] = True
                self._state["heat_active"] = True
                self._state["mode"] = "inspect"
                self._state["center_badge"] = "การ์ดจอ RTX 5090"
                comp = next(c for c in MODELS_CATALOG["gaming_pc"]["components"] if c["id"] == "gpu_rtx5090")
                reply_th = comp["description_th"]

            # 6. โฟกัสห้องเผาไหม้ 1,890°C
            elif any(
                k in lower
                for k in (
                    "ห้องเผาไหม้",
                    "ดูห้องเผาไหม้",
                    "เผาไหม้",
                    "ห้องจุดระเบิด",
                    "เตาเผา",
                    "combustion chamber",
                    "combustion",
                    "chamber",
                )
            ):
                self._state["active_model"] = "jet_engine"
                self._state["exploded"] = True
                self._state["xray_active"] = True
                self._state["heat_active"] = True
                self._state["power_level"] = 100
                self._state["selected_component"] = "combustion_chamber"
                self._state["mode"] = "inspect"
                self._state["center_badge"] = "ห้องเผาไหม้ 1,890°C"
                comp = next(c for c in MODELS_CATALOG["jet_engine"]["components"] if c["id"] == "combustion_chamber")
                reply_th = comp["description_th"]

            # 7. สลับโมเดลเครื่องยนต์เจ็ท TF-02
            elif any(
                k in lower
                for k in (
                    "เครื่องยนต์เจ็ท",
                    "เครื่องเจ็ท",
                    "เทอร์โบแฟน",
                    "เครื่องยนต์",
                    "เจ็ท",
                    "tf-02",
                    "jet engine",
                    "turbofan",
                )
            ) and not any(k in lower for k in ("ปลอกหุ้ม", "ท่อขับไอพ่น", "ท่อไอพ่น", "ใบพัด", "อัดลม", "กังหัน", "เทอร์ไบน์", "แท่นยึด")):
                self._state["active_model"] = "jet_engine"
                self._state["exploded"] = False
                self._state["xray_active"] = False
                self._state["airflow_active"] = False
                self._state["selected_component"] = None
                self._state["mode"] = "overview"
                self._state["center_badge"] = "เครื่องยนต์เจ็ท TF-02"
                reply_th = "โหลดแบบจำลองเครื่องยนต์เทอร์โบแฟน TF-02 พร้อมวิเคราะห์ทุกชิ้นส่วนครับท่าน"

            # 8. สลับโมเดลคอมพิวเตอร์เกมมิ่ง
            elif any(
                k in lower
                for k in (
                    "คอมพิวเตอร์เกมมิ่ง",
                    "คอมพิวเตอร์",
                    "คอมเกมมิ่ง",
                    "พีซี",
                    "สเปคคอม",
                    "gaming pc",
                    "pc build",
                    "computer",
                )
            ):
                self._state["active_model"] = "gaming_pc"
                self._state["exploded"] = False
                self._state["xray_active"] = False
                self._state["selected_component"] = None
                self._state["mode"] = "overview"
                self._state["center_badge"] = "สร้างในรูปแบบ 3 มิติ"
                reply_th = "แสดงโครงสร้าง 3 มิติคอมพิวเตอร์เกมมิ่ง (RTX 5090) แล้วครับท่าน"

            # 9. สลับโมเดลเตาปฏิกรณ์อาร์ค รุ่นสร้างในถ้ำ (Mark I Cave Reactor)
            elif any(
                k in lower
                for k in (
                    "เตาอาร์ครุ่นถ้ำ",
                    "เตาปฏิกรณ์รุ่นถ้ำ",
                    "รุ่นถ้ำ",
                    "ในถ้ำ",
                    "สร้างในถ้ำ",
                    "เตาในถ้ำ",
                    "พัลเลเดียม",
                    "mark i",
                    "mark 1",
                    "mk 1",
                    "mk i",
                    "cave reactor",
                    "cave",
                )
            ) and not any(k in lower for k in ("แกนพัลเลเดียม", "ถ้วย", "ตะแกรง", "ขดลวด", "ท่อแก้ว", "ตัวเรือนเหล็ก", "ฐานแม่เหล็ก", "สายไฟ")):
                self._state["active_model"] = "cave_reactor"
                self._state["exploded"] = False
                self._state["xray_active"] = False
                self._state["airflow_active"] = False
                self._state["selected_component"] = None
                self._state["mode"] = "overview"
                self._state["center_badge"] = "เตาอาร์ครุ่นถ้ำ MK I"
                reply_th = "เปิดแบบจำลองเตาปฏิกรณ์อาร์ครุ่นแรกที่สร้างในถ้ำ (Mark I Palladium & Hand-Wound Copper) แล้วครับท่าน"

            # 9b. สลับโมเดลเตาปฏิกรณ์อาร์ค รุ่นธาตุสังเคราะห์ใหม่ (Mark VI New-Element Reactor)
            elif any(
                k in lower
                for k in (
                    "เตาอาร์คธาตุใหม่",
                    "เตาปฏิกรณ์ธาตุใหม่",
                    "ธาตุใหม่",
                    "เตาปฏิกรณ์อาร์ค",
                    "เตาปฏิกรณ์",
                    "เตาอาร์ค",
                    "อาร์ครีแอคเตอร์",
                    "อาร์ค",
                    "mark vi",
                    "mark 6",
                    "mk 6",
                    "mk vi",
                    "new element",
                    "arc reactor",
                )
            ) and not any(k in lower for k in ("แกนสามเหลี่ยม", "โครงเหล็ก", "คางหมู", "ห้องผลึก", "ขอบโลหะ", "ขาจับ")):
                self._state["active_model"] = "mark6_reactor"
                self._state["exploded"] = False
                self._state["xray_active"] = False
                self._state["airflow_active"] = False
                self._state["selected_component"] = None
                self._state["mode"] = "overview"
                self._state["center_badge"] = "เตาอาร์คธาตุใหม่ MK VI"
                reply_th = "เปิดแบบจำลองเตาปฏิกรณ์อาร์คแกนสามเหลี่ยมธาตุสังเคราะห์ใหม่ (Mark VI Lab Prototype) แล้วครับท่าน"

            # 10. สลับโหมดเอ็กซเรย์
            elif any(
                k in lower
                for k in (
                    "เอ็กซเรย์",
                    "เอกซเรย์",
                    "โหมดเอ็กซเรย์",
                    "โครงกระดูก",
                    "โครงลวด",
                    "โปร่งแสง",
                    "มองทะลุ",
                    "xray",
                    "x-ray",
                    "wireframe",
                )
            ):
                self._state["xray_active"] = not self._state["xray_active"]
                self._state["center_badge"] = "โหมดเอ็กซเรย์โฮโลแกรม" if self._state["xray_active"] else "สร้างในรูปแบบ 3 มิติ"
                reply_th = (
                    "เปิดโหมดเอ็กซเรย์โฮโลแกรมมองทะลุโครงสร้างแล้วครับท่าน"
                    if self._state["xray_active"]
                    else "ปิดโหมดเอ็กซเรย์กลับสู่มุมมองปกติแล้วครับท่าน"
                )

            # 11. สลับโหมดมือโฮโลแกรม 3 มิติ
            elif any(
                k in lower
                for k in (
                    "มือโฮโลแกรม",
                    "สลับมือ",
                    "เปิดมือ",
                    "ปิดมือ",
                    "ท่าทางมือ",
                    "จับวาง",
                    "gesture",
                    "hand",
                )
            ):
                self._state["gesture_active"] = not self._state["gesture_active"]
                reply_th = f"{'เปิด' if self._state['gesture_active'] else 'พัก'}ระบบควบคุมด้วยมือโฮโลแกรม 3 มิติแล้วครับท่าน"

            # 12. สร้างแบบจำลอง 3 มิติใหม่จากคำสั่งภาษาไทย
            elif re.match(r"^(?:สร้าง|ออกแบบ|ทำโมเดล|จำลอง|build|create|design)\s*", lower):
                target_prompt = re.sub(
                    r"^(?:สร้าง|ออกแบบ|ทำโมเดล|จำลอง|build|create|design)\s*(?:โมเดล|แบบจำลอง|3\s*มิติ|3d|a|an)?\s*",
                    "",
                    raw,
                    flags=re.IGNORECASE,
                ).strip()
                return self.build_custom_model(target_prompt or raw)

            # 13. ค้นหาและโฟกัสชิ้นส่วนเฉพาะ (รองรับชื่อภาษาไทยและคำพ้อง)
            else:
                matched = None
                matched_model = self._state["active_model"]
                for cid_key in ordered_keys:
                    cspec = all_models.get(cid_key)
                    if not cspec:
                        continue
                    for comp in cspec["components"]:
                        aliases = [a.lower() for a in comp.get("aliases_th", [])]
                        if (
                            comp["id"].replace("_", " ") in lower
                            or comp["badge"].lower() in lower
                            or comp["thai_name"].lower() in lower
                            or comp["name"].lower() in lower
                            or any(alias in lower for alias in aliases)
                        ):
                            matched = comp
                            matched_model = cid_key
                            break
                    if matched:
                        break
                if matched:
                    self._state["active_model"] = matched_model
                    self._state["selected_component"] = matched["id"]
                    self._state["mode"] = "inspect"
                    self._state["center_badge"] = matched["badge"]
                    reply_th = matched["description_th"]
                else:
                    reply_th = f"วิเคราะห์คำสั่ง '{raw}' บนพื้นที่ทำงานโฮโลแกรม 3 มิติแล้วครับท่าน"

            self._sync_temps_from_model()
            self._state["last_reply"] = reply_th
            self._state["last_reply_th"] = reply_th
            self._state["subtitle_words"] = reply_th.split()
            self._record_event(raw, reply_th)

        return {"status": "ok", "reply": reply_th, "reply_th": reply_th, "state": self.get_state()}

    # ==================== LIFECYCLE PROTOCOL ====================

    def execute_intent(self, intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_active:
            self.initialize()
        if intent == "build":
            return self.build_custom_model(str(params.get("prompt", "ต้นแบบ 3 มิติ")))
        if intent == "state":
            return {"status": "success", "result": self.get_state()}
        cmd = str(params.get("command") or params.get("query") or intent)
        res = self.process_command(cmd, model_id=params.get("model_id"))
        return {"status": "success", "result": res}

    def get_telemetry(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": "Hologram3DStudio",
                "active": self.is_active,
                "active_model": self._state["active_model"],
                "mode": self._state["mode"],
                "exploded": self._state["exploded"],
                "power_level": self._state["power_level"],
                "airflow_active": self._state["airflow_active"],
            }

    def shutdown(self) -> None:
        self.is_active = False
        logger.info("[HOLOGRAM_3D_STUDIO] Shut down cleanly.")


hologram_3d_manager = Hologram3DStudioManager()
hologram_3d_manager.initialize()

hologram_3d_bp = Blueprint("hologram_3d_studio", __name__)


@hologram_3d_bp.route("/api/hologram_3d/state", methods=["GET"])
def api_hologram_3d_state():
    return jsonify(hologram_3d_manager.get_state())


@hologram_3d_bp.route("/api/hologram_3d/command", methods=["POST"])
def api_hologram_3d_command():
    data = request.get_json(silent=True) or {}
    cmd = str(data.get("command") or "").strip()
    model_id = data.get("model_id")
    if not cmd and not model_id:
        return jsonify({"status": "error", "error": "กรุณาระบุคำสั่งภาษาไทยครับท่าน"}), 400
    if not cmd and model_id:
        cmd = str(model_id)
    return jsonify(hologram_3d_manager.process_command(cmd, model_id=model_id))


@hologram_3d_bp.route("/api/hologram_3d/build", methods=["POST"])
def api_hologram_3d_build():
    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"status": "error", "error": "กรุณาระบุชื่อโมเดล 3 มิติที่ต้องการสร้างครับท่าน"}), 400
    return jsonify(hologram_3d_manager.build_custom_model(prompt))


@hologram_3d_bp.route("/api/hologram_3d/reset", methods=["POST"])
def api_hologram_3d_reset():
    return jsonify(hologram_3d_manager.process_command("ประกอบกลับ"))


@hologram_3d_bp.route("/api/hologram_3d/save_preview", methods=["POST"])
def api_hologram_3d_save_preview():
    import base64
    from pathlib import Path

    data = request.get_json(silent=True) or {}
    name = re.sub(r"[^a-zA-Z0-9_\-]", "", str(data.get("name") or "preview"))[:48] or "preview"
    data_url = str(data.get("image") or "")
    if "," in data_url:
        data_url = data_url.split(",", 1)[1]
    if not data_url:
        return jsonify({"status": "error", "error": "Missing image"}), 400
    out_dir = Path(r"C:\Users\sanio\.gemini\antigravity\brain\892c8379-08c6-4b0b-b70a-aa28a67ca136")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{name}.png"
    out_path.write_bytes(base64.b64decode(data_url))
    return jsonify({"status": "ok", "path": str(out_path)})


def register_hologram_3d_routes(app: Flask) -> None:
    """Safely registers Hologram 3D Studio routes on a Flask app instance."""
    if "hologram_3d_studio" not in app.blueprints:
        app.register_blueprint(hologram_3d_bp)
        logger.info("[HOLOGRAM_3D_STUDIO] Blueprint routes registered cleanly.")
