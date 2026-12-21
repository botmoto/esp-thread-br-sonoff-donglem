set(dongle_m_embedded_rcp_gbl)
if(CONFIG_ESP_BR_BOARD_SONOFF_DONGLE_M)
    get_filename_component(dongle_m_repo_root "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
    if(DONGLE_M_PRIVATE_RADIO)
        set(profile_tool "${dongle_m_repo_root}/tools/release/dongle_m_radio.py")
        execute_process(
            COMMAND "${PYTHON}" "${profile_tool}" "${DONGLE_M_PRIVATE_RADIO}"
                    "${CMAKE_CURRENT_BINARY_DIR}/dongle_m_private_radio.h"
            OUTPUT_VARIABLE dongle_m_embedded_rcp_gbl OUTPUT_STRIP_TRAILING_WHITESPACE
            COMMAND_ERROR_IS_FATAL ANY)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
                     "${profile_tool}" "${dongle_m_repo_root}/tools/release/dongle_m_radios.json"
                     "${dongle_m_embedded_rcp_gbl}")
    else()
        # This is intentionally a private, permission-cleared build input until
        # its permanent Sonoff provenance and attribution record is approved.
        # There is no fallback image: a Dongle-M build must fail closed if this
        # exact fixture is unavailable or changes unexpectedly.
        set(dongle_m_embedded_rcp_gbl
            "${dongle_m_repo_root}/.local/firmware/donglem_mg24_openthread_stable_2.4.4_115200.gbl")
        execute_process(
            COMMAND "${PYTHON}" "${dongle_m_repo_root}/tools/release/verify_dongle_m_rcp_firmware.py"
                    --firmware "${dongle_m_embedded_rcp_gbl}"
                    --expected-size 120264
                    --expected-sha256 d134ae0b0d3082598cb89434212ec40043c37ab338e8ac5fefa48cfe672a2a5f
            RESULT_VARIABLE dongle_m_rcp_verify_result
            OUTPUT_VARIABLE dongle_m_rcp_verify_output
            ERROR_VARIABLE dongle_m_rcp_verify_error)
        if(NOT dongle_m_rcp_verify_result EQUAL 0)
            message(FATAL_ERROR "Dongle-M embedded RCP verification failed: ${dongle_m_rcp_verify_error}${dongle_m_rcp_verify_output}")
        endif()
        string(STRIP "${dongle_m_rcp_verify_output}" dongle_m_rcp_verify_output)
        message(STATUS "${dongle_m_rcp_verify_output}")
    endif()
endif()

idf_component_register(SRCS "esp_ot_br.c" "dongle_m_embedded_rcp.c" "dongle_m_rcp_startup.c"
                       INCLUDE_DIRS "."
                       EMBED_TXTFILES ${project_dir}/server_certs/ca_cert.pem
                       )

if(CONFIG_ESP_BR_BOARD_SONOFF_DONGLE_M)
    if(DONGLE_M_PRIVATE_RADIO)
        target_compile_definitions(${COMPONENT_LIB} PRIVATE DONGLE_M_PRIVATE_RADIO=1)
        target_include_directories(${COMPONENT_LIB} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    endif()
    # RENAME_TO makes the C interface independent of the private source path;
    # ALIGN 4 is explicit even though the GBL is byte-addressable.
    target_add_binary_data(${COMPONENT_LIB} "${dongle_m_embedded_rcp_gbl}" "BINARY"
                           RENAME_TO "dongle_m_rcp_gbl" ALIGN 4)
endif()
