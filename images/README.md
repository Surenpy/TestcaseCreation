# Image Reference for Test Case Generation

## Quick Start

Place your UI screenshots, wireframes, or mockups in the `images/` folder with names matching your Jira story keys.

## Image Naming Examples

For the Car Customization Platform (Epic CS-1):

### ✅ Correct Naming
```
CS-3.png                      # Main screenshot for story CS-3 (Browse Car Models)
CS-3_homepage.jpg             # Homepage view for CS-3
CS-3-mockup.png              # Design mockup for CS-3
CS-4_customization.png       # Car customization UI for CS-4
CS-4_color_picker.jpg        # Color selection screen for CS-4
CS-5_price_breakdown.png     # Price details page for CS-5
CS-6_login_screen.jpg        # Login/signup form for CS-6
CS-7_booking_page.png        # Booking confirmation for CS-7
```

### ❌ Incorrect Naming (Won't Be Detected)
```
car_models.png               # No story key
screenshot_1.jpg             # No story key
CS3.png                      # Missing hyphen
cs-3.png                     # Wrong case (should be uppercase)
design.png                   # No story key
```

## Naming Pattern

The system looks for files matching these patterns:
- `{STORY-KEY}.*`           # CS-3.png, CS-4.jpg
- `{STORY-KEY}_*`           # CS-3_login.png, CS-3_error.jpg  
- `{STORY-KEY}-*`           # CS-3-v1.png, CS-3-mockup.jpg

Where `{STORY-KEY}` is your Jira story key (e.g., CS-3, PROJ-42, etc.)

## Image Types to Include

### 1. Screenshots (Actual UI)
Best for: Existing features, production UI, real application state
```
CS-3_actual_ui.png
CS-4_live_page.jpg
```

### 2. Mockups (Design)
Best for: New features, proposed designs, UI concepts
```
CS-3_mockup.png
CS-4_design.jpg
CS-4_wireframe.png
```

### 3. Multiple States
Include different states of the same feature:
```
CS-3_default.png            # Initial state
CS-3_filled.png             # Form filled out
CS-3_error.png              # Error state
CS-3_success.png            # Success state
```

### 4. Annotations
Add annotations to clarify expectations:
```
CS-4_annotated.png          # With arrows, labels, notes
CS-4_specifications.jpg     # With dimensions, colors
```

## Sample Image Organization

```
images/
├── CS-3.png                    # Browse Car Models - Main view
├── CS-3_filters.png            # Browse Car Models - Filtering options
├── CS-4_customize.png          # Customize Car - Main interface
├── CS-4_color_picker.png       # Customize Car - Color selection
├── CS-4_engine_options.png     # Customize Car - Engine variants
├── CS-4_accessories.png        # Customize Car - Add-ons selection
├── CS-5_price_detail.png       # Price Breakdown - Full breakdown
├── CS-5_download_pdf.png       # Price Breakdown - PDF export
├── CS-6_signup_form.png        # Create Account - Registration
├── CS-6_email_verify.png       # Create Account - Email confirmation
├── CS-7_dealership_map.png     # Book Car - Location selection
├── CS-7_payment_form.png       # Book Car - Payment interface
└── CS-7_confirmation.png       # Book Car - Booking confirmed
```

## Image Quality Tips

### ✅ Do
- Use clear, high-resolution images (at least 1024px wide)
- Ensure text is readable in screenshots
- Capture full screen/section (not partial crops)
- Include relevant UI context (navigation, headers)
- Show realistic data (not Lorem Ipsum)
- Use consistent resolution across images

### ❌ Don't
- Use blurry or low-res images
- Include sensitive/production data
- Crop out important context
- Mix different design versions
- Use heavily compressed images

## Testing Your Images

After adding images, run:
```bash
python zephyr_agent_epic_to_tc_reviewable.py epic CS-1
```

Look for these messages in output:
```
  Generating test cases for story: CS-4
    📸 Found 2 image(s) for CS-4
    📸 Analyzing 2 image(s) for better test case generation...
```

If you see "Found 0 image(s)", check your naming convention.

## Example: Before and After

### Without Images
```
Test Steps:
1. Navigate to car customization page
2. Select a color
3. Select an engine
4. Verify price updates
```

### With Images (After AI Analysis)
```
Test Steps:
1. Navigate to car customization page
2. Click on the 'Exterior Color' dropdown in the left panel
3. Select 'Midnight Blue' from the color palette grid
4. Scroll to 'Engine & Performance' section
5. Click on '2.0L Turbo Engine' card
6. Verify the 'Total Price' in the right summary panel updates to $32,500
7. Verify the '+ $2,000 Engine Upgrade' line item appears in price breakdown
```

## Supported Formats

- ✅ PNG (.png) - Recommended for screenshots
- ✅ JPEG (.jpg, .jpeg) - Good for photographs/mockups
- ✅ GIF (.gif) - Animated states (first frame used)
- ✅ WebP (.webp) - Modern compressed format

Max file size: 20MB per image (API limit)

## Advanced Usage

### Multiple Languages
For multilingual apps, organize by language:
```
images/
├── en/
│   ├── CS-3_browse.png
│   └── CS-4_customize.png
└── es/
    ├── CS-3_browse.png
    └── CS-4_customize.png
```

Then set: `IMAGE_FOLDER=./images/en` in .env

### Versioned Designs
Track design iterations:
```
CS-3_v1.png        # First design
CS-3_v2.png        # Updated design
CS-3_final.png     # Final approved
```

System will use all matching images (up to 5 per story).

## Troubleshooting

### "Found 0 image(s)"
- Check story key is uppercase and exact match
- Verify extension is supported (.png, .jpg, etc.)
- Confirm IMAGE_FOLDER path is correct
- Check ENABLE_IMAGE_ANALYSIS=true in .env

### "Error encoding image"
- Check file isn't corrupted
- Verify file permissions
- Ensure file size is < 20MB
- Try converting to PNG format

### Test Steps Not Improved
- Ensure using vision model (gpt-4o)
- Check images are clear and high-res
- Verify UI elements are visible
- Add more detailed mockups/annotations

## Getting Started Checklist

- [ ] Create `images/` folder in project root
- [ ] Set `ENABLE_IMAGE_ANALYSIS=true` in .env
- [ ] Set `OPENAI_VISION_MODEL=gpt-4o` in .env
- [ ] Add screenshots/mockups with correct naming
- [ ] Verify OpenAI API key has vision model access
- [ ] Run test generation and check for "📸 Found X image(s)" messages
- [ ] Review generated test cases for image-enhanced steps

## Need Help?

See:
- IMAGE_E2E_TESTING_GUIDE.md - Complete feature guide
- USAGE_GUIDE.md - General usage instructions
- README.md - Project overview
