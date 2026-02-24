#!/usr/bin/env python3
"""
通过 HTTP API 测试番茄钟功能
"""

import requests
import time
import json

BASE_URL = "http://localhost:8766"

def test_api():
    """通过API测试番茄钟"""
    print("通过HTTP API测试番茄钟...")
    
    # 测试status接口
    print("\n1. 测试状态接口...")
    try:
        resp = requests.get(f"{BASE_URL}/status", timeout=2)
        print(f"   状态码: {resp.status_code}")
        print(f"   状态: {resp.json()}")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试focus和break选项接口
    print("\n2. 测试时长选项接口...")
    try:
        focus_resp = requests.get(f"{BASE_URL}/focus-options", timeout=2)
        break_resp = requests.get(f"{BASE_URL}/break-options", timeout=2)
        print(f"   专注选项: {focus_resp.json()}")
        print(f"   休息选项: {break_resp.json()}")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试开始功能
    print("\n3. 测试开始功能...")
    try:
        resp = requests.post(f"{BASE_URL}/start", timeout=2)
        print(f"   状态码: {resp.status_code}")
        print(f"   响应: {resp.json()}")
        
        # 等待3秒，观察倒计时
        time.sleep(3)
        
        # 检查状态
        resp = requests.get(f"{BASE_URL}/status", timeout=2)
        status = resp.json()
        print(f"   运行状态: {status['running']}")
        print(f"   剩余时间: {status['remaining_seconds']}秒")
        
        if not status['running']:
            print("   错误: 启动后未运行")
            return False
            
        if status['remaining_seconds'] >= 60:
            print("   错误: 倒计时未递减")
            return False
            
        print("   ✓ 倒计时正常运行")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试暂停功能
    print("\n4. 测试暂停功能...")
    try:
        resp = requests.post(f"{BASE_URL}/pause", timeout=2)
        print(f"   状态码: {resp.status_code}")
        print(f"   响应: {resp.json()}")
        
        # 等待3秒
        time.sleep(3)
        
        # 检查状态
        resp = requests.get(f"{BASE_URL}/status", timeout=2)
        status = resp.json()
        
        if status['running']:
            print("   错误: 暂停后仍在运行")
            return False
            
        print("   ✓ 暂停成功")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试重置功能
    print("\n5. 测试重置功能...")
    try:
        resp = requests.post(f"{BASE_URL}/reset", timeout=2)
        print(f"   状态码: {resp.status_code}")
        print(f"   响应: {resp.json()}")
        
        # 检查状态
        resp = requests.get(f"{BASE_URL}/status", timeout=2)
        status = resp.json()
        
        expected_seconds = 60  # 测试模式下1分钟
        if status['remaining_seconds'] != expected_seconds:
            print(f"   警告: 期望剩余{expected_seconds}秒，实际{status['remaining_seconds']}秒")
        else:
            print(f"   ✓ 重置成功，时间为{expected_seconds}秒")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试设置专注时长
    print("\n6. 测试设置专注时长...")
    try:
        for minutes in [15, 25, 45]:
            resp = requests.post(f"{BASE_URL}/set-focus", json={"minutes": minutes}, timeout=2)
            print(f"   设置{minutes}分钟: {resp.json()}")
            
            resp = requests.get(f"{BASE_URL}/status", timeout=2)
            status = resp.json()
            
            if status['focus_minutes'] != minutes:
                print(f"   错误: 设置{minutes}分钟后实际为{status['focus_minutes']}")
                return False
        
        print("   ✓ 专注时长设置成功")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    # 测试设置休息时长
    print("\n7. 测试设置休息时长...")
    try:
        for minutes in [5, 10, 15]:
            resp = requests.post(f"{BASE_URL}/set-break", json={"minutes": minutes}, timeout=2)
            print(f"   设置{minutes}分钟: {resp.json()}")
            
            resp = requests.get(f"{BASE_URL}/status", timeout=2)
            status = resp.json()
            
            if status['break_minutes'] != minutes:
                print(f"   错误: 设置{minutes}分钟后实际为{status['break_minutes']}")
                return False
        
        print("   ✓ 休息时长设置成功")
    except Exception as e:
        print(f"   错误: {e}")
        return False
    
    print("\n✓ 所有API测试通过")
    return True

if __name__ == "__main__":
    success = test_api()
    exit(0 if success else 1)
