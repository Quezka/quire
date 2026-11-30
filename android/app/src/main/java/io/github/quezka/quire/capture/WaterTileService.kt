package io.github.quezka.quire.capture

import android.service.quicksettings.TileService
import io.github.quezka.quire.R
import io.github.quezka.quire.container

/** Quick-settings tile "Water": pull down, tap = one glass logged, no app. */
class WaterTileService : TileService() {
    override fun onStartListening() = show()

    override fun onClick() {
        val water = applicationContext.container.water
        val drunk = water.drinkGlass()
        applicationContext.container.notifier.cancelWater()
        applicationContext.container.notifier.drankToast(drunk, water.profile().reminderGoal)
        show()
    }

    private fun show() {
        val tile = qsTile ?: return
        val water = applicationContext.container.water
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            tile.subtitle = getString(R.string.water_tile_sub, water.drunkToday(), water.profile().reminderGoal)
        }
        tile.updateTile()
    }
}
