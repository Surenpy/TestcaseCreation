# Image-Enhanced & E2E Test Case Generation Guide

## Overview

The enhanced test case generator now supports:
1. **📸 Image Analysis** - AI analyzes UI screenshots/mockups to generate precise, actionable test steps
2. **🔗 End-to-End (E2E) Tests** - Automatically generates integration test scenarios spanning multiple user stories

## Features

### 1. Image-Enhanced Test Generation

#### How It Works
- Place UI screenshots, wireframes, or mockups in the `./images` folder
- Name files matching your Jira story keys (e.g., `CS-3.png`, `CS-3_login.jpg`)
- The AI vision model analyzes images to understand UI elements, layout, and workflows
- Generates test steps that reference specific buttons, fields, and navigation elements

#### Image Naming Conventions
```
./images/
  CS-3.png                  # Main screenshot for story CS-3
  CS-3_login.jpg            # Login screen for CS-3
  CS-3-mockup.png           # Mockup design for CS-3
  CS-4_screenshot_1.png     # Multiple images for CS-4
  CS-4_screenshot_2.png
```

#### Supported Image Formats
- PNG (.png)
- JPEG (.jpg, .jpeg)
- GIF (.gif)
- WebP (.webp)

#### Benefits
✅ More precise test steps referencing actual UI elements
✅ Better validation of visual design requirements
✅ Accurate field names, button labels, and navigation flows
✅ Catches UI/UX issues early in test design

### 2. End-to-End (E2E) Test Generation

#### How It Works
- Analyzes all user stories under an epic
- Identifies logical user journeys spanning multiple features
- Generates comprehensive E2E scenarios testing complete workflows
- Validates data flow and state persistence across features

#### E2E Test Scenarios Generated
- **Sequential Flows**: Complete user journeys from start to finish
- **Integration Points**: Cross-feature data validation
- **Error Recovery**: Rollback and cancellation scenarios
- **State Persistence**: Data maintained across multiple steps

#### Example E2E Scenario
For a Car Customization epic with stories:
- CS-3: Browse Car Models
- CS-4: Customize Car
- CS-5: View Price Breakdown
- CS-6: Create Account
- CS-7: Book the Car

**Generated E2E Test:**
```
TC_E2E_CS_1_001: Complete car purchase journey
Steps:
1. [CS-3] Browse available car models and select one
2. [CS-4] Customize color, engine, and add accessories
3. [CS-5] Review and verify final price breakdown
4. [CS-6] Create new user account
5. [CS-7] Complete booking with payment
6. Verify confirmation email and booking ID generated
```

## Configuration

### Environment Variables (.env)

```bash
# Vision Model Configuration
OPENAI_VISION_MODEL=gpt-4o          # Vision-capable model
ENABLE_IMAGE_ANALYSIS=true          # Enable/disable image analysis

# Image Settings
IMAGE_FOLDER=./images               # Path to images folder

# E2E Test Generation
GENERATE_E2E_TESTS=true             # Enable/disable E2E tests
E2E_MIN_STORIES=2                   # Minimum stories for E2E (default: 2)
E2E_MAX_STORIES=4                   # Maximum stories per E2E (default: 4)
```

## Usage

### Step 1: Prepare Images (Optional)
```bash
# Create images folder
mkdir images

# Add your UI screenshots/mockups
# Name them matching your Jira story keys
cp ~/screenshots/login_page.png images/CS-3.png
cp ~/mockups/customize_car.jpg images/CS-4_mockup.jpg
```

### Step 2: Run Test Generation
```bash
# Generate test cases with image analysis and E2E tests
python zephyr_agent_epic_to_tc_reviewable.py epic CS-1
```

### Step 3: Review Generated Tests
The system generates:
- ✅ Individual test cases for each story (with image-enhanced steps if images provided)
- ✅ E2E test scenarios covering multiple stories
- ✅ Coverage analysis showing test coverage across requirements

### Output Example

```
Processing epic CS-1 for test case generation...
Extracting information for epic: CS-1
Searching for user stories linked to epic CS-1...
  ✅ Found 7 issues using next-gen approach
Extracted epic with 7 user stories

  Generating test cases for story: CS-8
  Generating test cases for story: CS-7
  Generating test cases for story: CS-6
  Generating test cases for story: CS-5
    📸 Found 2 image(s) for CS-5
    📸 Analyzing 2 image(s) for better test case generation...
  Generating test cases for story: CS-4
    📸 Found 1 image(s) for CS-4
    📸 Analyzing 1 image(s) for better test case generation...
  Generating test cases for story: CS-3

🔗 Generating End-to-End Test Scenarios...
   Stories available: 7
   Generating E2E scenario covering 4 stories in sequence...
   ✅ Generated 2 E2E test scenarios

Test cases saved to CSV: ./output/test_cases_CS_1_20260224T143052Z.csv
Test cases saved to JSON: ./output/test_cases_CS_1_20260224T143052Z.json
```

## Test Case Types

### Individual Story Tests
- **Positive Tests**: Happy path scenarios
- **Negative Tests**: Error handling and validation
- **Boundary Tests**: Edge cases and limits

### E2E Tests
- **Type**: E2E
- **Tags**: e2e, integration, workflow
- **Priority**: High (by default)
- **Source**: Multiple story keys (comma-separated)

## Best Practices

### For Image-Enhanced Testing
1. **Use clear, high-resolution screenshots** showing actual UI
2. **Include all states**: Default, filled, error, success
3. **Annotate mockups** if provided by design team
4. **Update images** when UI changes
5. **Multiple angles**: Provide different views/states of same feature

### For E2E Testing
1. **Logical ordering**: Ensure stories follow natural user flow
2. **Complete workflows**: E2E tests should cover start-to-finish journeys
3. **Realistic data**: Use test data that makes sense across features
4. **State validation**: Check data persistence at each integration point
5. **Error scenarios**: Include rollback/cancellation E2E tests

## Example: Car Customization Platform

### Story Images
```
images/
  CS-3_browse_models.png      # Car listing page
  CS-4_customize_color.png    # Color picker UI
  CS-4_customize_engine.png   # Engine selection
  CS-5_price_breakdown.png    # Price details page
  CS-6_signup_form.png        # Registration form
  CS-7_booking_payment.png    # Payment page
```

### Generated Test Cases

**Individual (Image-Enhanced):**
```json
{
  "tc_id": "TC_CS_4_001",
  "tc_title": "Verify car customization with color selection",
  "test_steps": [
    "Click on 'Customize' button on the selected car model",
    "Click on the 'Exterior Color' dropdown menu",
    "Select 'Midnight Blue' from the color palette",
    "Click on 'Engine Variant' section",
    "Select '2.0L Turbo' from available engines",
    "Verify live price updates in the right panel",
    "Click 'Add Sunroof' accessory checkbox",
    "Verify total price reflects all customizations"
  ],
  "test_type": "Positive"
}
```

**E2E Scenario:**
```json
{
  "tc_id": "TC_E2E_CS_1_001",
  "tc_title": "E2E: Complete car selection, customization, and booking",
  "test_steps": [
    "[CS-3] Navigate to car models page and browse available vehicles",
    "[CS-3] Filter by 'SUV' category and price range $30k-$50k",
    "[CS-3] Click on 'Toyota Highlander' model card",
    "[CS-4] Customize exterior color to 'Pearl White'",
    "[CS-4] Select 'Hybrid 2.5L' engine variant",
    "[CS-4] Add 'Premium Package' accessories",
    "[CS-5] Review price breakdown showing base + customizations",
    "[CS-5] Verify taxes and registration fees calculated",
    "[CS-6] Click 'Create Account' and register with email",
    "[CS-6] Verify email confirmation received",
    "[CS-7] Select preferred dealership location",
    "[CS-7] Complete booking with $500 payment",
    "[CS-7] Verify booking confirmation with unique ID",
    "Verify booking appears in 'My Orders' dashboard"
  ],
  "test_type": "E2E",
  "tags": "e2e,integration,workflow,cs-3,cs-4,cs-5,cs-6,cs-7"
}
```

## Troubleshooting

### Images Not Being Detected
- Check image naming matches story keys exactly
- Verify IMAGE_FOLDER path is correct
- Ensure image formats are supported (.png, .jpg, .jpeg, .gif, .webp)
- Check ENABLE_IMAGE_ANALYSIS is set to `true`

### E2E Tests Not Generated
- Verify GENERATE_E2E_TESTS is set to `true`
- Ensure epic has at least E2E_MIN_STORIES (default: 2)
- Check that stories have meaningful acceptance criteria
- Verify OpenAI API key is valid

### Vision Model Errors
- Confirm OPENAI_VISION_MODEL is set to a vision-capable model (e.g., gpt-4o, gpt-4-vision)
- Check image file sizes (< 20MB recommended)
- Verify OpenAI API quota and limits

## Cost Considerations

### Vision Model Usage
- Vision models (gpt-4o) are more expensive than text-only models
- Each image adds to token count
- Limit images to 5 per story (automatic limit in code)
- Use ENABLE_IMAGE_ANALYSIS=false to disable when not needed

### E2E Test Generation
- E2E tests use longer prompts (multiple stories)
- Consider adjusting E2E_MAX_STORIES to control complexity
- Set GENERATE_E2E_TESTS=false to skip E2E generation

## Support

For issues or questions:
1. Check this guide and USAGE_GUIDE.md
2. Review .env configuration
3. Check error messages in console output
4. Verify OpenAI API key and quota

## Future Enhancements

🔮 Planned features:
- Video analysis for complex UI workflows
- Automatic screenshot capture from running applications
- AI-suggested image improvements
- Dynamic E2E scenario optimization
- Cross-epic E2E tests
- Performance test scenario generation
