# Artwork

The header master is 2000 × 720. The wrist display shows the Reinforce input sequence from the HELLDIVERS 2 catalog. Back and Scan use the companion’s button icons. The other thirteen keys use the [upstream plugin’s catalog icons](https://github.com/jslay88/streamcontroller_helldivers_2/tree/e9eaa2e25ae8298342ca2c5adb94c87022c9244e/assets/icons), based on [nvigneux’s stratagem artwork](https://github.com/nvigneux/Helldivers-2-Stratagems-icons-svg).

The square avatar master is 1254 × 1254. Run the following command with Pillow installed to downscale both masters with Lanczos resampling. It writes the 1000 × 360 Store thumbnail and the 96 × 96 avatar used by the 32-pixel action picker icon.

```sh
python docs/branding/export.py
```
