// Standalone UMG test harness for Path A virtual menu cursor verification inside UE 4.19 / Android.
// Uses REAL UButton delegates (OnHovered, OnUnhovered, OnPressed, OnReleased, OnClicked) — never calls OnClicked.Broadcast().

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "PathACursorTestWidget.generated.h"

class UCanvasPanel;
class UButton;
class UTextBlock;

UCLASS()
class DARKLAB_API UPathACursorTestWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	UPathACursorTestWidget(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintCallable, Category = "Path A Test")
	void ResetCounters();

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	UFUNCTION() void OnStartHovered();
	UFUNCTION() void OnStartUnhovered();
	UFUNCTION() void OnStartPressed();
	UFUNCTION() void OnStartReleased();
	UFUNCTION() void OnStartClicked();

	UFUNCTION() void OnExitHovered();
	UFUNCTION() void OnExitUnhovered();
	UFUNCTION() void OnExitPressed();
	UFUNCTION() void OnExitReleased();
	UFUNCTION() void OnExitClicked();

	void RefreshStatusText();

private:
	UPROPERTY() UCanvasPanel* RootCanvas;
	UPROPERTY() UButton* StartButton;
	UPROPERTY() UButton* ExitButton;
	UPROPERTY() UTextBlock* StatusText;

	int32 StartHoverCount;
	int32 StartUnhoverCount;
	int32 StartPressCount;
	int32 StartReleaseCount;
	int32 StartClickCount;

	int32 ExitHoverCount;
	int32 ExitUnhoverCount;
	int32 ExitPressCount;
	int32 ExitReleaseCount;
	int32 ExitClickCount;

	bool bStartCurrentlyHovered;
	bool bExitCurrentlyHovered;
	bool bStartCurrentlyPressed;
	bool bExitCurrentlyPressed;
};
