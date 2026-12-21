/* SPDX-License-Identifier: Apache-2.0 */
#pragma once

#include "cJSON.h"
#include "esp_http_server.h"

// Send a completed snapshot outside the Thread lock. The caller owns the tree.
// ESP_ERR_NO_MEM means no bytes were sent. Free the tree before sending a 500.
esp_err_t esp_br_send_status(httpd_req_t *req, cJSON *snapshot);
