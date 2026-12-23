// Path A virtual menu cursor implementation for Unreal Engine 4.19.
// Uses IInputProcessor + FSlateApplication::ProcessMouseMoveEvent / ProcessMouseButtonDownEvent / ProcessMouseButtonUpEvent.
// Strictly avoids post-4.19 APIs (no GetDebugName override, no NativeOnInitialized).

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Framework/Application/IInputProcessor.h"
#include "VirtualMenuCursorCore.h"
#include "VirtualMenuCursor.generated.h"

class UCanvasPanel;
class UCanvasPanelSlot;
class UBorder;
class FGenericWindow;
class FSlateApplication;

/**
 * Pure visual cursor overlay rendered at high Z-order.
 * Always HitTestInvisible so it NEVER blocks LocateWindowUnderMouse / FHittestGrid.
 */
UCLASS()
class DARKLAB_API UVirtualCursorWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	void UpdateCursorScreenPosition(const FVector2D& ScreenSpacePos, bool bVisible, bool bIsPressed);

protected:
	// UE 4.19 compatible programmatic UMG construction (NativeOnInitialized was added in UE 4.21).
	virtual TSharedRef<SWidget> RebuildWidget() override;

private:
	UPROPERTY()
	UCanvasPanel* RootCanvas;

	UPROPERTY()
	UBorder* CursorOuter;

	UPROPERTY()
	UBorder* CursorInner;

	UCanvasPanelSlot* CursorSlot;
};

/**
 * Path A Slate input pre-processor for menu virtual mouse control.
 * - Intercepts raw touch events ONLY when active (bIsMenu || bShowingMenu or test mode).
 * - Consumes raw touch events so UMG buttons beneath the finger do not double-fire.
 * - Injects synthetic mouse Move/Down/Up events with TGuardValue<bool> re-entrancy protection.
 * - Never passes nullptr to ProcessMouseButtonDownEvent; aborts cleanly if no valid FGenericWindow exists.
 */
class DARKLAB_API FVirtualMenuCursorProcessor
	: public IInputProcessor
	, public TSharedFromThis<FVirtualMenuCursorProcessor>
{
public:
	FVirtualMenuCursorProcessor();
	virtual ~FVirtualMenuCursorProcessor();

	void SetCursorWidget(UVirtualCursorWidget* InWidget);
	void SetActive(bool bInActive);
	bool IsActive() const { return Core.IsActive(); }

	void Register();
	void Unregister();
	void ResetInteraction();

	void SetDirectDownUpMode(bool bDirectMode);
	void SetSensitivity(float InSensitivity);

	// Diagnostics (for test harness & adb logcat verification).
	FVector2D GetCursorPosition() const;
	bool HasActiveTouch() const { return Core.HasActivePointer(); }
	int32 GetActivePointerIndex() const { return Core.GetActivePointerIndex(); }
	bool IsVirtualButtonDown() const { return Core.IsVirtualLeftButtonDown(); }

	// Begin IInputProcessor interface (UE 4.19 compatible — no GetDebugName override)
	virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override;
	virtual bool HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	// End IInputProcessor interface

private:
	void RefreshBoundsFromWindow(FSlateApplication& SlateApp);
	void DispatchOutput(FSlateApplication& SlateApp, const FVirtualCursorOutput& Output);
	bool InjectMove(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos);
	bool InjectButtonDown(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos);
	bool InjectButtonUp(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos);
	TSharedPtr<FGenericWindow> ResolveValidPlatformWindow(FSlateApplication& SlateApp) const;
	FModifierKeysState GetSafeModifierKeys(FSlateApplication& SlateApp) const;
	void SyncVisualCursor();

	void BindAppLifecycleDelegates();
	void UnbindAppLifecycleDelegates();
	void OnAppDeactivated();
	void OnAppReactivated();

private:
	FVirtualMenuCursorCore Core;
	TWeakObjectPtr<UVirtualCursorWidget> CursorWidget;
	TSet<FKey> SyntheticPressedButtons;

	bool bIsRegistered;
	bool bIsInjectingSyntheticMouse;
	bool bLifecycleBound;

	FDelegateHandle DeactivateHandle;
	FDelegateHandle BackgroundHandle;
	FDelegateHandle ReactivateHandle;
};
