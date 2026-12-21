/* Copyright 2023 Dual Tachyon
 * https://github.com/DualTachyon
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 *     Unless required by applicable law or agreed to in writing, software
 *     distributed under the License is distributed on an "AS IS" BASIS,
 *     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 *     See the License for the specific language governing permissions and
 *     limitations under the License.
 */

#include <stdbool.h>
#include <stddef.h>
#include <string.h>

#include "driver/eeprom.h"
#include "driver/i2c.h"
#include "driver/system.h"
#include "driver/systick.h"

void EEPROM_ReadBuffer(uint16_t Address, void *pBuffer, uint8_t Size)
{
    I2C_Start();

    I2C_Write(0xA0);

    I2C_Write((Address >> 8) & 0xFF);
    I2C_Write((Address >> 0) & 0xFF);

    I2C_Start();

    I2C_Write(0xA1);

    I2C_ReadBuffer(pBuffer, Size);

    I2C_Stop();
}

// The EEPROM ignores its address (NACK) while an internal write cycle is in
// progress, so poll it instead of always sleeping for the worst case.
// Polling is only trusted once it has seen the chip busy: if the very first
// poll is ACKed (a write cannot finish that fast) ACK detection is not
// working, so fall back to the old fixed delay. If it never ACKs, the loop
// gives up after ~10ms (64 polls of ~160us), a little over the old delay.
static void EEPROM_WaitWriteComplete(void)
{
    for (unsigned int i = 0; i < 64; i++) {
        I2C_Start();
        const bool ack = I2C_Write(0xA0) == 0;
        I2C_Stop();

        if (ack) {
            if (i == 0)
                SYSTEM_DelayMs(8);
            return;
        }

        SYSTICK_DelayUs(100);
    }
}

void EEPROM_WriteBuffer(uint16_t Address, const void *pBuffer)
{
    if (pBuffer == NULL || Address >= 0x2000)
        return;


    uint8_t buffer[8];
    EEPROM_ReadBuffer(Address, buffer, 8);
    if (memcmp(pBuffer, buffer, 8) == 0) {
        return;
    }

    I2C_Start();
    I2C_Write(0xA0);
    I2C_Write((Address >> 8) & 0xFF);
    I2C_Write((Address >> 0) & 0xFF);
    I2C_WriteBuffer(pBuffer, 8);
    I2C_Stop();

    EEPROM_WaitWriteComplete();
}
