# 各型号写入字段速查（由 device_mapping/ 自动生成）

## 带 climate（温控）的型号：13 个

### T0x13
- `power` 字段：`fan_power`
- hvac 映射（写这些）：
  - auto → `{"fan_scene": "const_temperature"}`
  - off → `{"fan_scene": "fanmanual"}`
- 温度字段：`"const_temperature_value"`
- 温度范围：20 – 35
- 当前温度字段：`indoor_temperature`

### T0x21
- `power` 字段：`run_mode`
- hvac 映射（写这些）：
  - auto → `{"run_mode": "4"}`
  - cool → `{"run_mode": "2"}`
  - dry → `{"run_mode": "5"}`
  - fan_only → `{"run_mode": "1"}`
  - heat → `{"run_mode": "3"}`
  - off → `{"run_mode": "0"}`
- fan 映射（写这些）：
  - 1 → `{"fan_speed": "1"}` / 2 → `{"fan_speed": "2"}` / 3 → `{"fan_speed": "3"}` / 4 → `{"fan_speed": "4"}` / 5 → `{"fan_speed": "5"}` / 6 → `{"fan_speed": "6"}` / 7 → `{"fan_speed": "7"}` / auto → `{"fan_speed": "8"}` / off → `{"fan_speed": "0"}`
- preset 映射：electric_heat / electric_heat_swing / none / swing
- 温度字段：`["temperature", "small_temperature"]`
- 温度范围：17 – 30
- 当前温度字段：`room_temp`

### T0x44
- `power` 字段：`power`
- hvac 映射（写这些）：
  - auto → `{"mode": 1, "power": "on"}`
  - cool → `{"mode": 2, "power": "on"}`
  - dry → `{"mode": 3, "power": "on"}`
  - fan_only → `{"mode": 5, "power": "on"}`
  - heat → `{"mode": 4, "power": "on"}`
  - off → `{"power": "off"}`
- fan 映射（写这些）：
  - auto → `{"wind_speed": 102}` / high → `{"wind_speed": 90}` / low → `{"wind_speed": 30}` / medium → `{"wind_speed": 60}`
- preset 映射：boost / eco / none
- 温度字段：`"temperature"`
- 温度范围：set_temperature_lower_limit – set_temperature_upper_limit
- 当前温度字段：`screen_temperature_sensor_value`

### T0xAC
- `power` 字段：`power`
- hvac 映射（写这些）：
  - auto → `{"mode": "auto", "power": "on"}`
  - cool → `{"mode": "cool", "power": "on"}`
  - dry → `{"mode": "dry", "power": "on"}`
  - fan_only → `{"mode": "fan", "power": "on"}`
  - heat → `{"mode": "heat", "power": "on"}`
  - off → `{"power": "off"}`
- fan 映射（写这些）：
  - auto → `{"wind_speed": 102}` / full → `{"wind_speed": 100}` / high → `{"wind_speed": 80}` / low → `{"wind_speed": 40}` / medium → `{"wind_speed": 60}` / silent → `{"wind_speed": 20}`
- swing 映射：
  - both → `{"wind_swing_lr": "on", "wind_swing_ud": "on"}` / horizontal → `{"wind_swing_lr": "on", "wind_swing_ud": "off"}` / off → `{"wind_swing_lr": "off", "wind_swing_ud": "off"}` / vertical → `{"wind_swing_lr": "off", "wind_swing_ud": "on"}`
- preset 映射：boost / comfort / eco / none
- 温度字段：`["temperature", "small_temperature"]`
- 温度范围：17 – 30
- 当前温度字段：`indoor_temperature`

### T0xC1
- `power` 字段：`power`
- hvac 映射（写这些）：
  - heat → `{"heating_mode": 1, "power": "on"}`
  - off → `{"power": "off"}`
- 温度字段：`"heating_target_temperature"`
- 温度范围：30 – 75
- 当前温度字段：`heating_temperature`

### T0xC3
- `power` 字段：`dhw_power_state`
- hvac 映射（写这些）：
  - heat → `{"dhw_power_state": "on"}`
  - off → `{"dhw_power_state": "off"}`
- 温度字段：`"dhw_temp_set"`
- 温度范围：dhw_min_set_temp – dhw_max_set_temp
- 当前温度字段：`tank_actual_temp`

### T0xCA
- `power` 字段：`freezing_power`
- hvac 映射（写这些）：
  - cool → `{"freezing_power": "on"}`
  - off → `{"freezing_power": "off"}`
- 温度字段：`"freezing_temperature"`
- 温度范围：-30 – -10
- 当前温度字段：`freezing_real_temperature`

### T0xCC
- `power` 字段：`power`
- hvac 映射（写这些）：
  - cool → `{"mode.current": "cool", "power": "on"}`
  - dry → `{"mode.current": "dry", "power": "on"}`
  - fan_only → `{"mode.current": "fan", "power": "on"}`
  - heat → `{"mode.current": "heat", "power": "on"}`
  - off → `{"power": "off"}`
- fan 映射（写这些）：
  - auto → `{"wind_speed.level": 6}` / full → `{"wind_speed.level": 5}` / high → `{"wind_speed.level": 4}` / low → `{"wind_speed.level": 2}` / medium → `{"wind_speed.level": 3}` / silent → `{"wind_speed.level": 1}`
- swing 映射：
  - both → `{"swing.multiple": "true"}` / horizontal → `{"swing.louver_horizontal.enable": "true"}` / off → `{"swing.multiple": "false"}` / vertical → `{"swing.louver_vertical.enable": "true"}`
- preset 映射：boost / eco / humidify / none / selfclean / sterilize
- 温度字段：`"temperature.current"`
- 温度范围：17 – 30
- 当前温度字段：`temperature.room`

### T0xCD
- `power` 字段：`power`
- hvac 映射（写这些）：
  - heat → `{"power": "on"}`
  - off → `{"power": "off"}`
- preset 映射：标准 / 节能 / 速热
- 温度字段：`"temperature"`
- 温度范围：38 – 75
- 当前温度字段：`cur_temperature`

### T0xCF
- `power` 字段：`power_state`
- hvac 映射（写这些）：
  - auto → `{"cool_enable": "on", "heat_enable": "on", "power_state": "on", "run_mode": "auto"}`
  - cool → `{"cool_enable": "on", "power_state": "on", "run_mode": "cool"}`
  - heat → `{"heat_enable": "on", "power_state": "on", "run_mode": "heat"}`
  - off → `{"power_state": "off"}`
- 温度字段：`"temp_set"`
- 温度范围：5 – 70
- 当前温度字段：`cur_temp`

### T0xE2
- `power` 字段：`power`
- hvac 映射（写这些）：
  - heat → `{"power": "on"}`
  - off → `{"power": "off"}`
- 温度字段：`"temperature"`
- 温度范围：30 – 80
- 当前温度字段：`cur_temperature`

### T0xE3
- `power` 字段：`power`
- hvac 映射（写这些）：
  - heat → `{"mode": "shower", "power": "on"}`
  - off → `{"power": "off"}`
- 温度字段：`"temperature"`
- 温度范围：20 – 60
- 当前温度字段：`out_water_tem`

### T0xFB
- `power` 字段：`power`
- hvac 映射（写这些）：
  - heat → `{"power": "on"}`
  - off → `{"power": "off"}`
- 温度字段：`"temperature"`
- 温度范围：5 – 35
- 当前温度字段：`cur_temperature`

## 无 climate 的型号：33 个（按 platform 列可写实体）

- **T0x15**: SELECT(work_mode)
- **T0x17**: SWITCH(laundry, offline_voice_function); LIGHT(common_light)
- **T0x24**: SELECT(work_switch)
- **T0x26**: SWITCH(dehumidity_trigger, delay_enable, digit_led_enable, function_led_enable, smelly_trigger, wifi_led_enable); SELECT(bath_direction, blowing_direction, drying_direction, heating_direction, light_mode, mode)
- **T0x3D**: SWITCH(work_switch); SELECT(boil_target_temp, warm_target_temp)
- **T0x45**: (仅传感器)
- **T0x5D**: SWITCH(cleaning_switch, forced_deice_switch, power_switch, uv_sterilization_switch); SELECT(ice_making_mode)
- **T0x9B**: (仅传感器)
- **T0x9C**: SWITCH(b6_light, total_lock, total_power); SELECT(b3_function_control, b6_delay_gear_linkage_gear, b6_delay_time_value, b6_gear, b6_lock, b6_power_on_light…)
- **T0xA1**: SWITCH(anion, light, power, purifier, self_clean, sound…); SELECT(power_off_time, power_on_time, wind_speed); HUMIDIFIER(dehumidifier); BUTTON(reset_filter)
- **T0xB0**: SELECT(fire_power, pre_heat, work_mode)
- **T0xB2**: SELECT(work_mode, work_status)
- **T0xB3**: SELECT(downstair_mode, downstair_work_status, middlestair_mode, middlestair_work_status, upstair_mode, upstair_work_status)
- **T0xB6**: SWITCH(light, power, wisdom_wind); NUMBER(lightness); SELECT(gear, gesture, gesture_sensitivity_value, gesture_value, inverter, light…); BUTTON(left_stove_off, middle_stove_off, right_stove_off)
- **T0xB7**: SWITCH(left_dry_fire_protection, left_power, light_lampblack_mode); SELECT(left_cookmode, left_gear); LOCK(lock)
- **T0xB8**: SWITCH(carpet_switch); NUMBER(voice_level); SELECT(fan_setting, set_status, speed, sweep_mop_mode, water_level, water_tank_setting…); BUTTON(find)
- **T0xBC**: (仅传感器)
- **T0xBF**: (仅传感器)
- **T0xC2**: SWITCH(auto_deodorization, auto_eco, auto_rinse, dry, light_sensor, power…); SELECT(clean_mode, dry_gear, injector_position_normal, injector_position_woman, rinse_volume, seat_gear…)
- **T0xCE**: SWITCH(change_net_change_flg, clean_net_clean_flg, co2_check_enable, condensation_state, esp_enable, esp_state…); SELECT(fan_set, mode_state)
- **T0xD9**: SWITCH(db_control_status, db_power); SELECT(db_dehydration_speed, db_detergent, db_dry, db_location_selection, db_program, db_rinse_count…); LOCK(db_baby_lock)
- **T0xDA**: SWITCH(control_status, power); SELECT(mode, program)
- **T0xDB**: SWITCH(control_status, cycle_memory, eye_wash, flocks_switcher, microbubble, power…); SELECT(mode, program, water_level)
- **T0xDC**: SWITCH(ai_switch, control_status, light, power, prevent_wrinkle_switch, sterilize); SELECT(forget_no_worry_time, intensity)
- **T0xE1**: SWITCH(uvswitch, waterswitch); SELECT(air_set_hour, airswitch, dry_step_switch, dryswitch, wash_mode, work_status)
- **T0xE6**: SWITCH(power, summer_mode, winter_mode)
- **T0xE7**: SELECT(fire_level, work_status)
- **T0xEA**: SELECT(mode, rice_type, work_status)
- **T0xED**: SWITCH(cl_sterilization, cool, drainage, germicidal, heat, keep_warm…); NUMBER(custom_temperature_1, keep_warm_time); SELECT(cur_quantify, heat_start)
- **T0xF1**: SWITCH(power); SELECT(speed, work_mode)
- **T0xFA**: SWITCH(anion, display_on_off, temp_wind_switch); SELECT(lr_shake_switch, ud_shake_switch, voice); FAN(fan)
- **T0xFC**: SWITCH(anion, buzzer, power, waterions); SELECT(bias_gear, bright, gear, humidity, mode)
- **T0xFD**: SWITCH(airDry_on_off, buzzer, netIons_on_off, power, power_off_timer, power_on_timer); SELECT(bright_led, humidity_mode, light_color, wind_gear, wind_speed); HUMIDIFIER(humidifier)