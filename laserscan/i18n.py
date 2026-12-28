"""Song ngữ Việt / Anh. Dùng: tr("key", ten=gia_tri)."""
from __future__ import annotations

_lang = "vi"


def set_language(lang: str) -> None:
    global _lang
    _lang = "en" if str(lang).lower().startswith("en") else "vi"


def language() -> str:
    return _lang


def tr(key: str, **kw) -> str:
    pair = S.get(key)
    if pair is None:
        return key
    s = pair[1] if _lang == "en" else pair[0]
    return s.format(**kw) if kw else s


S: dict[str, tuple[str, str]] = {
    # ---------- chung ----------
    "title": ("LaserScan – quét laser tinh thể hóa Si", "LaserScan – laser scanning for Si crystallization"),
    "sim_tag": ("  [MÔ PHỎNG]", "  [SIMULATION]"),
    "tab_connect": ("Kết nối", "Connection"),
    "tab_control": ("Điều khiển", "Control"),
    "tab_recipe": ("Mẫu quét", "Scan pattern"),
    "tab_calib": ("Hiệu chuẩn", "Calibration"),
    "tab_config": ("Cấu hình", "Settings"),
    "error": ("Lỗi", "Error"),
    "ready": ("Sẵn sàng", "Ready"),
    "busy_fmt": ("Đang thực hiện: {name}...", "Working: {name}..."),
    "busy_wait": ("Đang bận, chờ tác vụ trước xong.", "Busy, wait for the current task to finish."),
    "task_err_fmt": ("LỖI ({name}): {err}", "ERROR ({name}): {err}"),
    # ---------- kết nối ----------
    "moc_port": ("Cổng MOC-01", "MOC-01 port"),
    "ard_port": ("Cổng Arduino", "Arduino port"),
    "scan": ("Tự dò cổng COM", "Auto-detect COM ports"),
    "connect": ("Kết nối", "Connect"),
    "disconnect": ("Ngắt kết nối", "Disconnect"),
    "not_connected": ("Chưa kết nối", "Not connected"),
    "sim_note": (" (chế độ mô phỏng)", " (simulation mode)"),
    "connected_fmt": ("Đã kết nối. MOC: {moc}, Arduino: {ard} [{fw}]",
                      "Connected. MOC: {moc}, Arduino: {ard} [{fw}]"),
    "sim_no_scan": ("Chế độ mô phỏng: không cần dò cổng.", "Simulation mode: no port scan needed."),
    "missing_ports": ("Thiếu cổng MOC-01 hoặc Arduino", "MOC-01 or Arduino port missing"),
    "ard_event_fmt": ("!!! Arduino: {e} (laser đã tự tắt)", "!!! Arduino: {e} (laser switched off)"),
    # ports.py
    "ports_found_fmt": ("Tìm thấy {n} cổng: {lst}", "Found {n} ports: {lst}"),
    "ard_found_fmt": ("  Arduino: {port}  [{id}]", "  Arduino: {port}  [{id}]"),
    "moc_found_fmt": ("  MOC-01 : {port}", "  MOC-01 : {port}"),
    "ard_none": ("  Không tìm thấy Arduino LASERGATE.", "  Arduino LASERGATE not found."),
    "moc_none": ("  Không tìm thấy MOC-01 (kiểm tra nguồn, cáp RS232, chế độ 'C' trên LCD).",
                 "  MOC-01 not found (check power, RS232 cable, 'C' mode on the LCD)."),
    # ---------- điều khiển ----------
    "pos_group": ("Vị trí (tọa độ máy, mm)", "Position (machine coordinates, mm)"),
    "homed_fmt": ("Về gốc: X {x}, Y {y}", "Homed: X {x}, Y {y}"),
    "yes": ("có", "yes"), "no": ("chưa", "no"),
    "read_pos": ("Đọc vị trí", "Read position"),
    "home_x": ("Về gốc X", "Home X"),
    "home_y": ("Về gốc Y", "Home Y"),
    "jog": ("Di chuyển tay (jog)", "Jog"),
    "jog_step": ("Bước (mm)", "Step (mm)"),
    "jog_speed": ("Tốc độ (mm/s)", "Speed (mm/s)"),
    "origin_group": ("Gốc mẫu", "Sample origin"),
    "set_origin": ("Đặt gốc mẫu = vị trí hiện tại", "Set sample origin = current position"),
    "goto_origin": ("Đi đến gốc mẫu", "Go to sample origin"),
    "origin_set_fmt": ("Gốc mẫu = ({x:.4f}, {y:.4f}) mm", "Sample origin = ({x:.4f}, {y:.4f}) mm"),
    "laser_group": ("Laser", "Laser"),
    "fire_time": ("Thời gian bắn (s)", "Fire time (s)"),
    "test_fire": ("Bắn thử (đứng yên)", "Test fire (stationary)"),
    "laser_off": ("TẮT LASER", "LASER OFF"),
    "fire_title": ("Bắn thử", "Test fire"),
    "fire_q": ("Laser sẽ bật. Đã đeo kính bảo hộ và kiểm soát chùm tia?",
               "The laser will turn on. Safety goggles on and beam controlled?"),
    "fire_done": ("Bắn thử xong.", "Test fire done."),
    "laser_off_log": ("Laser: TẮT", "Laser: OFF"),
    "laser_off_err_fmt": ("!!! Lỗi tắt laser: {e}", "!!! Laser off error: {e}"),
    # ---------- mẫu quét ----------
    "open_recipe": ("Mở recipe...", "Open recipe..."),
    "save_recipe": ("Lưu recipe...", "Save recipe..."),
    "name": ("Tên", "Name"),
    "pattern_type": ("Loại mẫu", "Pattern type"),
    "pattern_params": ("Tham số mẫu (tọa độ mẫu)", "Pattern parameters (sample coordinates)"),
    "choose_file": ("Chọn file...", "Choose file..."),
    "file_filter": ("Mẫu (*.csv *.gcode *.nc *.ngc *.txt)", "Patterns (*.csv *.gcode *.nc *.ngc *.txt)"),
    "pos_laser_sample": ("Vị trí, laser, mẫu", "Position, laser, sample"),
    "origin_x": ("Gốc mẫu X (mm, máy)", "Sample origin X (mm, machine)"),
    "origin_y": ("Gốc mẫu Y (mm, máy)", "Sample origin Y (mm, machine)"),
    "overscan": ("Overscan (mm)", "Overscan (mm)"),
    "overscan_ph_fmt": ("để trống = {v} (cấu hình)", "empty = {v} (settings)"),
    "current": ("Dòng nuôi laser (A)", "Laser drive current (A)"),
    "power_direct": ("Công suất đo trực tiếp (W)", "Directly measured power (W)"),
    "power_ph": ("để trống = tính từ dòng nuôi", "empty = from drive current"),
    "weff": ("Bề rộng hiệu dụng w_eff (mm)", "Effective width w_eff (mm)"),
    "sample_id": ("Mã mẫu", "Sample ID"),
    "notes": ("Ghi chú", "Notes"),
    "power_from_table_fmt": ("→ P = {p:.3f} W (theo bảng)", "→ P = {p:.3f} W (from table)"),
    "power_out_of_table": ("→ ngoài bảng dòng nuôi/công suất", "→ outside current/power table"),
    "err_pattern_title": ("Lỗi mẫu quét", "Pattern error"),
    "pt_raster": ("Raster (đường song song)", "Raster (parallel lines)"),
    "pt_line": ("Một đường thẳng", "Single line"),
    "pt_matrix": ("Ma trận thử nghiệm (v × p)", "Test matrix (v × p)"),
    "pt_dots": ("Mảng điểm", "Dot array"),
    "pt_bidi_test": ("Mẫu hiệu chuẩn đi–về", "Bidirectional calibration pattern"),
    "pt_file": ("Đọc từ file (CSV / G-code)", "From file (CSV / G-code)"),
    "f_x0": ("x0 (mm)", "x0 (mm)"), "f_y0": ("y0 (mm)", "y0 (mm)"),
    "f_w": ("Rộng w (mm)", "Width w (mm)"), "f_h": ("Cao h (mm)", "Height h (mm)"),
    "f_pitch": ("Bước đường p (mm)", "Line pitch p (mm)"),
    "f_v": ("Tốc độ v (mm/s)", "Speed v (mm/s)"),
    "f_scan_axis": ("Trục bắn", "Scan axis"),
    "f_bidirectional": ("Bắn hai chiều", "Bidirectional"),
    "f_axis": ("Trục", "Axis"),
    "f_other": ("Tọa độ trục kia (mm)", "Other-axis coordinate (mm)"),
    "f_a0": ("Bắt đầu (mm)", "Start (mm)"), "f_a1": ("Kết thúc (mm)", "End (mm)"),
    "f_cell_w": ("Rộng ô (mm)", "Cell width (mm)"), "f_cell_h": ("Cao ô (mm)", "Cell height (mm)"),
    "f_gap": ("Khoảng cách (mm)", "Gap (mm)"),
    "f_speeds": ("Các tốc độ (mm/s, cách bằng dấu phẩy)", "Speeds (mm/s, comma separated)"),
    "f_pitches": ("Các bước đường (mm)", "Pitches (mm)"),
    "f_nx": ("Số cột", "Columns"), "f_ny": ("Số hàng", "Rows"),
    "f_dx": ("dx (mm)", "dx (mm)"), "f_dy": ("dy (mm)", "dy (mm)"),
    "f_t": ("Thời gian chiếu (s; 1 số hoặc danh sách theo cột)", "Exposure time (s; one value or list per column)"),
    "f_path": ("Đường dẫn file", "File path"),
    "f_default_feed_mm_min": ("F mặc định (mm/phút)", "Default F (mm/min)"),
    "f_length": ("Chiều dài đường (mm)", "Line length (mm)"),
    "f_n_lines": ("Số đường mỗi tốc độ (chẵn)", "Lines per speed (even)"),
    # ---------- khung phải ----------
    "plan_btn": ("Lập kế hoạch / xem trước", "Plan / preview"),
    "frame_btn": ("Chạy viền (laser tắt)", "Trace frame (laser off)"),
    "run_btn": ("CHẠY", "RUN"),
    "pause_btn": ("Tạm dừng", "Pause"),
    "resume_btn": ("Tiếp tục", "Resume"),
    "stop_btn": ("DỪNG KHẨN", "E-STOP"),
    "estop_log": ("DỪNG KHẨN", "EMERGENCY STOP"),
    "estop_err_fmt": ("Lỗi dừng khẩn: {e}", "E-stop error: {e}"),
    "ax_x": ("X máy (mm)", "Machine X (mm)"), "ax_y": ("Y máy (mm)", "Machine Y (mm)"),
    "sum_counts_fmt": ("{n} phần tử | {b} đường bắn | {d} điểm | {s} bước lệnh",
                       "{n} elements | {b} burn lines | {d} dots | {s} command steps"),
    "sum_time_fmt": ("Thời gian ước tính: {t:.1f} phút (laser bật {tb:.1f} phút)",
                     "Estimated time: {t:.1f} min (laser on {tb:.1f} min)"),
    "sum_power_fmt": ("Công suất: {p}   w_eff = {w} mm", "Power: {p}   w_eff = {w} mm"),
    "sum_power_unknown": ("chưa xác định", "unknown"),
    "sum_bounds_fmt": ("Vùng máy (gồm overscan): X [{x0:.3f}, {x1:.3f}]  Y [{y0:.3f}, {y1:.3f}] mm",
                       "Machine area (incl. overscan): X [{x0:.3f}, {x1:.3f}]  Y [{y0:.3f}, {y1:.3f}] mm"),
    "sum_err": ("LỖI: ", "ERROR: "), "sum_warn": ("Cảnh báo: ", "Warning: "),
    "sum_header": ("v thực (mm/s)", "v actual (mm/s)"),
    "cannot_run": ("Không chạy được", "Cannot run"),
    "need_sample_title": ("Thiếu thông tin", "Missing information"),
    "need_sample": ("Nhập mã mẫu trước khi chạy (để ghi log).", "Enter a sample ID before running (for the log)."),
    "run_confirm_title": ("Xác nhận chạy", "Confirm run"),
    "run_confirm_fmt": ("Chạy {b} đường + {d} điểm, khoảng {t:.1f} phút.\nDòng nuôi {i} A. "
                        "Đã đeo kính bảo hộ, đóng che chùm?",
                        "Run {b} lines + {d} dots, about {t:.1f} min.\nDrive current {i} A. "
                        "Goggles on, beam enclosure closed?"),
    "run_done_fmt": ("Kết thúc: {st}, {e:.1f} s (ước tính {est:.1f} s). Log: {dir}",
                     "Finished: {st}, {e:.1f} s (estimated {est:.1f} s). Log: {dir}"),
    "quit_title": ("Thoát", "Quit"),
    "quit_q": ("Đang chạy. Dừng và thoát?", "A job is running. Stop and quit?"),
    # ---------- cấu hình ----------
    "cfg_x": ("Trục X", "X axis"), "cfg_y": ("Trục Y", "Y axis"),
    "cfg_timing": ("Thời gian / đồng bộ", "Timing / synchronization"),
    "cfg_moc": ("MOC-01", "MOC-01"), "cfg_laser": ("Arduino / laser", "Arduino / laser"),
    "cfg_table": ("Bảng dòng nuôi (A) → công suất (W)", "Drive current (A) → power (W) table"),
    "add_row": ("Thêm dòng", "Add row"), "del_row": ("Xóa dòng", "Delete row"),
    "save_cfg": ("Lưu cấu hình", "Save settings"),
    "cfg_saved_fmt": ("Đã lưu cấu hình vào {p}", "Settings saved to {p}"),
    "language": ("Ngôn ngữ giao diện", "Interface language"),
    "lang_restart": ("Đã lưu. Khởi động lại phần mềm để đổi ngôn ngữ.",
                     "Saved. Restart the program to change the language."),
    "data_dir_fmt": ("Thư mục dữ liệu: {p}", "Data folder: {p}"),
    "c_lead_mm": ("Bước vít me (mm)", "Lead screw pitch (mm)"),
    "c_step_angle_deg": ("Góc bước (°)", "Step angle (°)"),
    "c_microstep": ("Vi bước (trùng DIP)", "Microstep (match DIP)"),
    "c_travel_mm": ("Hành trình (mm)", "Travel (mm)"),
    "c_soft_min_mm": ("Giới hạn mềm dưới (mm)", "Soft limit min (mm)"),
    "c_soft_max_mm": ("Giới hạn mềm trên (mm)", "Soft limit max (mm)"),
    "c_hz_per_code": ("Hz trên mỗi mã tốc độ", "Hz per speed code"),
    "c_hz_per_code_calibrated": ("Đã hiệu chuẩn tốc độ", "Speed calibrated"),
    "c_max_speed_code": ("Mã tốc độ tối đa S", "Max speed code S"),
    "c_backlash_mm": ("Khe hở tổng (mm)", "Total backlash (mm)"),
    "c_port": ("Cổng COM", "COM port"), "c_baud": ("Baud", "Baud"),
    "c_reply_timeout_s": ("Chờ phản hồi (s)", "Reply timeout (s)"),
    "c_move_timeout_margin_s": ("Dự phòng thời gian chuyển động (s)", "Move timeout margin (s)"),
    "c_home_timeout_s": ("Chờ về gốc tối đa (s)", "Home timeout (s)"),
    "c_watchdog_ms": ("Watchdog Arduino (ms)", "Arduino watchdog (ms)"),
    "c_ping_interval_s": ("Chu kỳ ping (s)", "Ping interval (s)"),
    "c_table_date": ("Ngày đo bảng công suất", "Power table date"),
    "c_table_note": ("Ghi chú bảng", "Table note"),
    "c_start_latency_s": ("Trễ bắt đầu chuyển động (s)", "Motion start latency (s)"),
    "c_start_latency_calibrated": ("Đã hiệu chuẩn trễ", "Latency calibrated"),
    "c_laser_cmd_latency_s": ("Trễ lệnh laser (s)", "Laser command latency (s)"),
    "c_overscan_mm": ("Overscan mặc định (mm)", "Default overscan (mm)"),
    "c_laser_on_correction_s": ("Bù thời điểm bật laser (s)", "Laser-on timing correction (s)"),
    "c_cmd_overhead_s": ("Chi phí mỗi lệnh (s)", "Per-command overhead (s)"),
    "c_travel_speed_mm_s": ("Tốc độ di chuyển không bắn (mm/s)", "Travel speed (mm/s)"),
    "c_takeup_mm": ("Đoạn khử khe hở (mm)", "Backlash take-up (mm)"),
    "c_total_latency_s": ("Trễ tổng CR→OK đo được (s)", "Measured total CR→OK latency (s)"),
    # ---------- hiệu chuẩn ----------
    "cal_speed_group": ("1. Hiệu chuẩn tốc độ f(S)", "1. Speed calibration f(S)"),
    "cal_speed_help": ("Bàn chạy đi–về quanh vị trí hiện tại (tối đa +quãng dài nhất). "
                       "Đo thời gian từ lúc gửi lệnh đến 'OK' với hai quãng đường; "
                       "hiệu số loại bỏ trễ cố định.",
                       "The stage moves back and forth around the current position (up to +longest distance). "
                       "Time from command to 'OK' is measured for two distances; "
                       "the difference cancels fixed latency."),
    "cal_axis": ("Trục", "Axis"),
    "cal_codes": ("Các mã tốc độ S", "Speed codes S"),
    "cal_dist": ("Hai quãng đường (mm)", "Two distances (mm)"),
    "cal_run_speed": ("Chạy hiệu chuẩn tốc độ", "Run speed calibration"),
    "cal_row_fmt": ("  S={s:3d}: f = {f:8.1f} Hz (danh định {fn:8.1f}), t_c = {tc:6.1f} ms",
                    "  S={s:3d}: f = {f:8.1f} Hz (nominal {fn:8.1f}), t_c = {tc:6.1f} ms"),
    "cal_speed_res_fmt": ("Trục {ax}: hz_per_code = {k:.4f} (danh định 30.5556), độ tản {sp:.2f} %, "
                          "trễ tổng t_c ≈ {tc:.1f} ms",
                          "Axis {ax}: hz_per_code = {k:.4f} (nominal 30.5556), spread {sp:.2f} %, "
                          "total latency t_c ≈ {tc:.1f} ms"),
    "cal_speed_nonlin": ("CẢNH BÁO: f/(S+1) không hằng số, quan hệ không tuyến tính.",
                         "WARNING: f/(S+1) is not constant, relation is non-linear."),
    "cal_apply_q_fmt": ("Ghi hz_per_code = {k:.4f} cho trục {ax} và lưu cấu hình?",
                        "Write hz_per_code = {k:.4f} for axis {ax} and save settings?"),
    "cal_bidi_group": ("2. Đo trễ và khe hở bằng mẫu bắn đi–về", "2. Latency and backlash from a bidirectional burn"),
    "cal_bidi_help": (
        "Bước 1: nạp mẫu đi–về vào tab Mẫu quét, đặt gốc mẫu, chạy trên mẫu thử.\n"
        "Bước 2: dưới kính hiển vi, đo độ dịch d của các đường VỀ so với các đường ĐI, "
        "theo chiều dương của trục bắn (µm). d dương nếu đường về nằm lệch về phía dương.\n"
        "Bước 3: nhập d cho hai tốc độ, bấm Tính. Mô hình: d = 2·v·ε + B, "
        "ε là sai số trễ bắt đầu, B là khe hở tổng còn lại.",
        "Step 1: load the bidirectional pattern into the Scan pattern tab, set the origin, run it on a test sample.\n"
        "Step 2: under a microscope, measure the shift d of the RETURN lines relative to the FORWARD lines, "
        "along the positive scan axis (µm). d is positive if return lines are shifted toward +.\n"
        "Step 3: enter d for both speeds and press Compute. Model: d = 2·v·ε + B, "
        "ε = start-latency error, B = remaining total backlash."),
    "cal_v1": ("Tốc độ v1 (mm/s)", "Speed v1 (mm/s)"),
    "cal_v2": ("Tốc độ v2 (mm/s)", "Speed v2 (mm/s)"),
    "cal_len": ("Chiều dài đường (mm)", "Line length (mm)"),
    "cal_pitch": ("Bước đường (mm)", "Line pitch (mm)"),
    "cal_load_bidi": ("Nạp mẫu đi–về vào tab Mẫu quét", "Load bidirectional pattern into Scan pattern tab"),
    "cal_loaded": ("Đã nạp mẫu đi–về. Đặt gốc mẫu rồi bấm CHẠY.", "Pattern loaded. Set the origin, then press RUN."),
    "cal_d1": ("d tại v1 (µm)", "d at v1 (µm)"),
    "cal_d2": ("d tại v2 (µm)", "d at v2 (µm)"),
    "cal_compute": ("Tính và ghi vào cấu hình", "Compute and write to settings"),
    "cal_bidi_res_fmt": ("ε = {eps_ms:+.2f} ms, B = {b_um:+.1f} µm → bù bật laser {corr_ms:.2f} ms, "
                         "khe hở {bl_um:.1f} µm (đã lưu)",
                         "ε = {eps_ms:+.2f} ms, B = {b_um:+.1f} µm → laser-on correction {corr_ms:.2f} ms, "
                         "backlash {bl_um:.1f} µm (saved)"),
    "cal_need_diff_v": ("v1 và v2 phải khác nhau rõ rệt.", "v1 and v2 must differ clearly."),
    "cal_neg_backlash": ("Cảnh báo: khe hở tính ra âm, kiểm tra lại dấu của d.",
                         "Warning: computed backlash is negative, check the sign of d."),
    "cal_misc_group": ("3. Chẩn đoán", "3. Diagnostics"),
    "rtt_btn": ("Đo trễ PC ↔ Arduino", "Measure PC ↔ Arduino latency"),
    "rtt_fmt": ("Trễ khứ hồi PC↔Arduino: trung vị {med:.2f} ms, p95 {p95:.2f} ms, max {mx:.2f} ms",
                "PC↔Arduino round trip: median {med:.2f} ms, p95 {p95:.2f} ms, max {mx:.2f} ms"),
    "both_btn": ("Thử gửi lệnh Y khi X đang chạy", "Try sending Y while X is moving"),
    "both_res_fmt": ("Phản hồi: {r}. Vị trí sau: X={x} bước, Y={y} bước (Y kỳ vọng +400 nếu chạy được).",
                     "Replies: {r}. Final: X={x} steps, Y={y} steps (Y +400 expected if it works)."),
    # ---------- planner ----------
    "pl_speed_dev_fmt": ("#{i} {tag}: v yêu cầu {v:g} → thực {va:.4f} mm/s (lệch {dev:+.1f}%)",
                         "#{i} {tag}: requested v {v:g} → actual {va:.4f} mm/s ({dev:+.1f}%)"),
    "pl_too_slow_fmt": ("#{i}: v = {v:g} mm/s nhỏ hơn tốc độ nhỏ nhất {vmin:.4f} mm/s (tăng vi bước để chạy chậm hơn)",
                        "#{i}: v = {v:g} mm/s is below the minimum {vmin:.4f} mm/s (increase microstepping)"),
    "pl_too_fast_fmt": ("#{i}: v = {v:g} mm/s vượt tốc độ tối đa {vmax:.3f} mm/s (S ≤ {smax})",
                        "#{i}: v = {v:g} mm/s exceeds the maximum {vmax:.3f} mm/s (S ≤ {smax})"),
    "pl_soft_fmt": ("Trục {ax}: hành trình cần [{lo:.3f}, {hi:.3f}] mm vượt giới hạn mềm [{a}, {b}] mm "
                    "(đã gồm overscan {os} mm)",
                    "Axis {ax}: required travel [{lo:.3f}, {hi:.3f}] mm exceeds soft limits [{a}, {b}] mm "
                    "(incl. overscan {os} mm)"),
    "pl_os_bl_fmt": ("overscan {os} mm < khe hở trục {ax} {bl} mm", "overscan {os} mm < backlash of axis {ax} {bl} mm"),
    # ---------- executor ----------
    "ex_not_homed": ("Chưa về gốc cơ khí (Home) cả hai trục: giới hạn mềm vô nghĩa.",
                     "Both axes must be homed first: soft limits are meaningless otherwise."),
    "ex_plan_err": ("Kế hoạch có lỗi: ", "Plan has errors: "),
    "ex_aborted": ("Đã dừng theo yêu cầu.", "Stopped on request."),
    "ex_err_fmt": ("LỖI: {e}", "ERROR: {e}"),
    "ex_laser_fail": ("!!! KHÔNG TẮT ĐƯỢC LASER – TẮT NGUỒN LASER BẰNG TAY !!!",
                      "!!! LASER COULD NOT BE SWITCHED OFF – SWITCH OFF LASER POWER MANUALLY !!!"),
    "ex_early_fmt": ("Bàn dừng sớm hơn dự kiến ({when}). Kiểm tra hiệu chuẩn tốc độ (hz_per_code) "
                     "và trễ start_latency_s.",
                     "Stage stopped earlier than expected ({when}). Check speed calibration (hz_per_code) "
                     "and start_latency_s."),
    "ex_before_on": ("trước khi bật laser", "before laser on"),
    "ex_during_on": ("trong lúc laser bật", "while laser on"),
    "pg_move_fmt": ("di chuyển {ax} → {t:.3f}", "move {ax} → {t:.3f}"),
    "pg_burn_fmt": ("bắn #{i} {tag}", "burn #{i} {tag}"),
    "pg_dot_fmt": ("chiếu điểm #{i} {t:g} s", "dot #{i} {t:g} s"),
}
