# Pick a test with: idf.py -DTEST=test_imu ...
if(NOT DEFINED TEST OR "${TEST}" STREQUAL "")
    set(TEST "test_i2c_scan")
endif()
message(STATUS "Board test: ${TEST}")

idf_component_register(SRCS "${TEST}.c"
                       INCLUDE_DIRS "."
                       PRIV_REQUIRES esp_driver_i2c esp_timer mpu6050 max30102)
