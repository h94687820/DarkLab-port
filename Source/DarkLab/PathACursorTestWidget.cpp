// Standalone UMG test harness for Path A virtual menu cursor verification inside UE 4.19 / Android.

#include "PathACursorTestWidget.h"
#include "Blueprint/WidgetTree.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Button.h"
#include "Components/TextBlock.h"
#include "Components/Border.h"

UPathACursorTestWidget::UPathACursorTestWidget(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
	, RootCanvas(nullptr)
	, StartButton(nullptr)
	, ExitButton(nullptr)
	, StatusText(nullptr)
	, StartHoverCount(0)
	, StartUnhoverCount(0)
	, StartPressCount(0)
	, StartReleaseCount(0)
	, StartClickCount(0)
	, ExitHoverCount(0)
	, ExitUnhoverCount(0)
	, ExitPressCount(0)
	, ExitReleaseCount(0)
	, ExitClickCount(0)
	, bStartCurrentlyHovered(false)
	, bExitCurrentlyHovered(false)
	, bStartCurrentlyPressed(false)
	, bExitCurrentlyPressed(false)
{
}

TSharedRef<SWidget> UPathACursorTestWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		RootCanvas = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("PathATestRoot"));
		WidgetTree->RootWidget = RootCanvas;

		UBorder* Bg = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("PathATestBg"));
		Bg->SetBrushColor(FLinearColor(0.03f, 0.04f, 0.06f, 0.90f));
		if (UCanvasPanelSlot* BgSlot = Cast<UCanvasPanelSlot>(RootCanvas->AddChild(Bg)))
		{
			BgSlot->SetAnchors(FAnchors(0.15f, 0.15f, 0.85f, 0.85f));
			BgSlot->SetOffsets(FMargin(0.0f));
		}

		// Start Button
		StartButton = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), TEXT("PathATestStartButton"));
		StartButton->OnHovered.AddDynamic(this, &UPathACursorTestWidget::OnStartHovered);
		StartButton->OnUnhovered.AddDynamic(this, &UPathACursorTestWidget::OnStartUnhovered);
		StartButton->OnPressed.AddDynamic(this, &UPathACursorTestWidget::OnStartPressed);
		StartButton->OnReleased.AddDynamic(this, &UPathACursorTestWidget::OnStartReleased);
		StartButton->OnClicked.AddDynamic(this, &UPathACursorTestWidget::OnStartClicked);
		UTextBlock* StartLabel = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("StartLabel"));
		StartLabel->SetText(FText::FromString(TEXT("START (TEST)")));
		StartButton->AddChild(StartLabel);
		if (UCanvasPanelSlot* StartSlot = Cast<UCanvasPanelSlot>(RootCanvas->AddChild(StartButton)))
		{
			StartSlot->SetAnchors(FAnchors(0.32f, 0.35f, 0.32f, 0.35f));
			StartSlot->SetAlignment(FVector2D(0.5f, 0.5f));
			StartSlot->SetSize(FVector2D(260.0f, 80.0f));
		}

		// Exit Button
		ExitButton = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), TEXT("PathATestExitButton"));
		ExitButton->OnHovered.AddDynamic(this, &UPathACursorTestWidget::OnExitHovered);
		ExitButton->OnUnhovered.AddDynamic(this, &UPathACursorTestWidget::OnExitUnhovered);
		ExitButton->OnPressed.AddDynamic(this, &UPathACursorTestWidget::OnExitPressed);
		ExitButton->OnReleased.AddDynamic(this, &UPathACursorTestWidget::OnExitReleased);
		ExitButton->OnClicked.AddDynamic(this, &UPathACursorTestWidget::OnExitClicked);
		UTextBlock* ExitLabel = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("ExitLabel"));
		ExitLabel->SetText(FText::FromString(TEXT("EXIT (TEST)")));
		ExitButton->AddChild(ExitLabel);
		if (UCanvasPanelSlot* ExitSlot = Cast<UCanvasPanelSlot>(RootCanvas->AddChild(ExitButton)))
		{
			ExitSlot->SetAnchors(FAnchors(0.68f, 0.35f, 0.68f, 0.35f));
			ExitSlot->SetAlignment(FVector2D(0.5f, 0.5f));
			ExitSlot->SetSize(FVector2D(260.0f, 80.0f));
		}

		StatusText = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("PathATestStatus"));
		if (UCanvasPanelSlot* StatusSlot = Cast<UCanvasPanelSlot>(RootCanvas->AddChild(StatusText)))
		{
			StatusSlot->SetAnchors(FAnchors(0.5f, 0.65f, 0.5f, 0.65f));
			StatusSlot->SetAlignment(FVector2D(0.5f, 0.5f));
			StatusSlot->SetSize(FVector2D(900.0f, 180.0f));
		}

		RefreshStatusText();
	}

	return Super::RebuildWidget();
}

void UPathACursorTestWidget::ResetCounters()
{
	StartHoverCount = StartUnhoverCount = StartPressCount = StartReleaseCount = StartClickCount = 0;
	ExitHoverCount = ExitUnhoverCount = ExitPressCount = ExitReleaseCount = ExitClickCount = 0;
	bStartCurrentlyHovered = bExitCurrentlyHovered = false;
	bStartCurrentlyPressed = bExitCurrentlyPressed = false;
	RefreshStatusText();
}

void UPathACursorTestWidget::OnStartHovered() { ++StartHoverCount; bStartCurrentlyHovered = true; RefreshStatusText(); }
void UPathACursorTestWidget::OnStartUnhovered() { ++StartUnhoverCount; bStartCurrentlyHovered = false; RefreshStatusText(); }
void UPathACursorTestWidget::OnStartPressed() { ++StartPressCount; bStartCurrentlyPressed = true; RefreshStatusText(); }
void UPathACursorTestWidget::OnStartReleased() { ++StartReleaseCount; bStartCurrentlyPressed = false; RefreshStatusText(); }
void UPathACursorTestWidget::OnStartClicked() { ++StartClickCount; RefreshStatusText(); }

void UPathACursorTestWidget::OnExitHovered() { ++ExitHoverCount; bExitCurrentlyHovered = true; RefreshStatusText(); }
void UPathACursorTestWidget::OnExitUnhovered() { ++ExitUnhoverCount; bExitCurrentlyHovered = false; RefreshStatusText(); }
void UPathACursorTestWidget::OnExitPressed() { ++ExitPressCount; bExitCurrentlyPressed = true; RefreshStatusText(); }
void UPathACursorTestWidget::OnExitReleased() { ++ExitReleaseCount; bExitCurrentlyPressed = false; RefreshStatusText(); }
void UPathACursorTestWidget::OnExitClicked() { ++ExitClickCount; RefreshStatusText(); }

void UPathACursorTestWidget::RefreshStatusText()
{
	if (!StatusText)
	{
		return;
	}

	const FString Summary = FString::Printf(
		TEXT("PATH A UMG TEST (real Slate mouse events)\n")
		TEXT("START  H:%d U:%d P:%d R:%d Click:%d  [Hovered=%d Pressed=%d]\n")
		TEXT("EXIT   H:%d U:%d P:%d R:%d Click:%d  [Hovered=%d Pressed=%d]"),
		StartHoverCount, StartUnhoverCount, StartPressCount, StartReleaseCount, StartClickCount,
		bStartCurrentlyHovered ? 1 : 0, bStartCurrentlyPressed ? 1 : 0,
		ExitHoverCount, ExitUnhoverCount, ExitPressCount, ExitReleaseCount, ExitClickCount,
		bExitCurrentlyHovered ? 1 : 0, bExitCurrentlyPressed ? 1 : 0);

	StatusText->SetText(FText::FromString(Summary));
	UE_LOG(LogTemp, Log, TEXT("%s"), *Summary);
}
