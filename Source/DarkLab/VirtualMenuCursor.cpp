// Path A virtual menu cursor implementation for Unreal Engine 4.19.

#include "VirtualMenuCursor.h"
#include "Blueprint/WidgetTree.h"
#include "Blueprint/WidgetLayoutLibrary.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Border.h"
#include "Framework/Application/SlateApplication.h"
#include "GenericPlatform/GenericWindow.h"
#include "GenericPlatform/GenericApplication.h"
#include "HAL/PlatformTime.h"
#include "Input/Events.h"
#include "InputCoreTypes.h"
#include "Misc/CoreDelegates.h"
#include "Widgets/SWindow.h"

// ============================================================================
// UVirtualCursorWidget (Visual overlay only — always HitTestInvisible)
// ============================================================================

TSharedRef<SWidget> UVirtualCursorWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		RootCanvas = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("VirtualCursorRootCanvas"));
		RootCanvas->SetVisibility(ESlateVisibility::HitTestInvisible);
		WidgetTree->RootWidget = RootCanvas;

		// High-contrast square pointer reticle (zero external .uasset dependency).
		CursorOuter = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("VirtualCursorOuter"));
		CursorOuter->SetBrushColor(FLinearColor(0.0f, 0.0f, 0.0f, 0.85f));
		CursorOuter->SetPadding(FMargin(2.0f));
		CursorOuter->SetVisibility(ESlateVisibility::HitTestInvisible);

		CursorInner = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("VirtualCursorInner"));
		CursorInner->SetBrushColor(FLinearColor(1.0f, 1.0f, 1.0f, 0.95f));
		CursorInner->SetVisibility(ESlateVisibility::HitTestInvisible);
		CursorOuter->SetContent(CursorInner);

		CursorSlot = Cast<UCanvasPanelSlot>(RootCanvas->AddChild(CursorOuter));
		if (CursorSlot)
		{
			CursorSlot->SetAnchors(FAnchors(0.0f, 0.0f, 0.0f, 0.0f));
			CursorSlot->SetAlignment(FVector2D(0.5f, 0.5f));
			CursorSlot->SetSize(FVector2D(18.0f, 18.0f));
			CursorSlot->SetPosition(FVector2D(0.0f, 0.0f));
		}
	}

	SetVisibility(ESlateVisibility::Collapsed);
	return Super::RebuildWidget();
}

void UVirtualCursorWidget::UpdateCursorScreenPosition(const FVector2D& ScreenSpacePos, bool bVisible, bool bIsPressed)
{
	if (!bVisible)
	{
		if (GetVisibility() != ESlateVisibility::Collapsed)
		{
			SetVisibility(ESlateVisibility::Collapsed);
		}
		return;
	}

	// Keep HitTestInvisible so the cursor visual never blocks Slate hit-testing below it.
	if (GetVisibility() != ESlateVisibility::HitTestInvisible)
	{
		SetVisibility(ESlateVisibility::HitTestInvisible);
	}

	if (CursorInner)
	{
		CursorInner->SetBrushColor(bIsPressed
			? FLinearColor(0.95f, 0.35f, 0.15f, 1.0f)
			: FLinearColor(1.0f, 1.0f, 1.0f, 0.95f));
	}

	if (CursorSlot)
	{
		const FGeometry& Geo = GetCachedGeometry();
		FVector2D LocalPos;
		if (Geo.GetLocalSize().X > 0.0f && Geo.GetLocalSize().Y > 0.0f)
		{
			LocalPos = Geo.AbsoluteToLocal(ScreenSpacePos);
		}
		else
		{
			const float Scale = FMath::Max(0.01f, UWidgetLayoutLibrary::GetViewportScale(this));
			LocalPos = ScreenSpacePos / Scale;
		}
		CursorSlot->SetPosition(LocalPos);
	}
}

// ============================================================================
// FVirtualMenuCursorProcessor (Path A — IInputProcessor + ProcessMouse* APIs)
// ============================================================================

FVirtualMenuCursorProcessor::FVirtualMenuCursorProcessor()
	: bIsRegistered(false)
	, bIsInjectingSyntheticMouse(false)
	, bLifecycleBound(false)
{
}

FVirtualMenuCursorProcessor::~FVirtualMenuCursorProcessor()
{
	// Do NOT call AsShared() in destructor (unsafe for TSharedFromThis).
	// Owner (AMainPlayerController::EndPlay) must call Unregister() while the shared pointer is alive.
	UnbindAppLifecycleDelegates();
	SyntheticPressedButtons.Empty();
}

void FVirtualMenuCursorProcessor::SetCursorWidget(UVirtualCursorWidget* InWidget)
{
	CursorWidget = InWidget;
	SyncVisualCursor();
}

void FVirtualMenuCursorProcessor::SetDirectDownUpMode(bool bDirectMode)
{
	FVirtualCursorConfig Cfg = Core.GetConfig();
	Cfg.bDirectDownUpMode = bDirectMode;
	Core.SetConfig(Cfg);
}

void FVirtualMenuCursorProcessor::SetSensitivity(float InSensitivity)
{
	FVirtualCursorConfig Cfg = Core.GetConfig();
	Cfg.Sensitivity = FMath::Clamp(InSensitivity, 0.25f, 4.0f);
	Core.SetConfig(Cfg);
}

FVector2D FVirtualMenuCursorProcessor::GetCursorPosition() const
{
	const FVirtualCursorPoint P = Core.GetCursorPos();
	return FVector2D(P.X, P.Y);
}

void FVirtualMenuCursorProcessor::Register()
{
	if (bIsRegistered)
	{
		return;
	}

	if (FSlateApplication::IsInitialized())
	{
		// Single-argument overload guaranteed compatible with UE 4.19.
		FSlateApplication::Get().RegisterInputPreProcessor(AsShared());
		bIsRegistered = true;
		BindAppLifecycleDelegates();
	}
}

void FVirtualMenuCursorProcessor::Unregister()
{
	UnbindAppLifecycleDelegates();

	if (Core.IsActive())
	{
		ResetInteraction();
		SetActive(false);
	}

	if (bIsRegistered)
	{
		if (FSlateApplication::IsInitialized())
		{
			FSlateApplication::Get().UnregisterInputPreProcessor(AsShared());
		}
		bIsRegistered = false;
	}
}

void FVirtualMenuCursorProcessor::SetActive(bool bInActive)
{
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication& SlateApp = FSlateApplication::Get();
		RefreshBoundsFromWindow(SlateApp);

		FVirtualCursorOutput Out;
		Core.SetActive(bInActive, Out);
		DispatchOutput(SlateApp, Out);
	}
	else
	{
		FVirtualCursorOutput Unused;
		Core.SetActive(bInActive, Unused);
		SyntheticPressedButtons.Empty();
	}

	SyncVisualCursor();
}

void FVirtualMenuCursorProcessor::ResetInteraction()
{
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication& SlateApp = FSlateApplication::Get();
		FVirtualCursorOutput Out;
		Core.OnLostTouchOrDeactivated(Out);
		DispatchOutput(SlateApp, Out);
	}
	else
	{
		FVirtualCursorOutput Unused;
		Core.OnLostTouchOrDeactivated(Unused);
		SyntheticPressedButtons.Empty();
	}

	SyncVisualCursor();
}

void FVirtualMenuCursorProcessor::Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor)
{
	(void)DeltaTime;
	(void)Cursor;

	if (!Core.IsActive())
	{
		return;
	}

	RefreshBoundsFromWindow(SlateApp);

	FVirtualCursorOutput Out;
	Core.Tick(FPlatformTime::Seconds(), Out);
	if (Out.ActionCount > 0)
	{
		DispatchOutput(SlateApp, Out);
	}

	SyncVisualCursor();
}

bool FVirtualMenuCursorProcessor::HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	if (bIsInjectingSyntheticMouse || !Core.IsActive() || !MouseEvent.IsTouchEvent())
	{
		return false;
	}

	RefreshBoundsFromWindow(SlateApp);

	const FVector2D ScreenPos = MouseEvent.GetScreenSpacePosition();
	FVirtualCursorOutput Out;
	Core.OnTouchMoved(static_cast<int32_t>(MouseEvent.GetPointerIndex()), ScreenPos.X, ScreenPos.Y, FPlatformTime::Seconds(), Out);
	DispatchOutput(SlateApp, Out);
	SyncVisualCursor();

	return Out.bConsumeRawInput;
}

bool FVirtualMenuCursorProcessor::HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	if (bIsInjectingSyntheticMouse || !Core.IsActive() || !MouseEvent.IsTouchEvent())
	{
		return false;
	}

	RefreshBoundsFromWindow(SlateApp);

	const FVector2D ScreenPos = MouseEvent.GetScreenSpacePosition();
	FVirtualCursorOutput Out;
	Core.OnTouchStarted(static_cast<int32_t>(MouseEvent.GetPointerIndex()), ScreenPos.X, ScreenPos.Y, FPlatformTime::Seconds(), Out);
	DispatchOutput(SlateApp, Out);
	SyncVisualCursor();

	return Out.bConsumeRawInput;
}

bool FVirtualMenuCursorProcessor::HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	if (bIsInjectingSyntheticMouse || !Core.IsActive() || !MouseEvent.IsTouchEvent())
	{
		return false;
	}

	RefreshBoundsFromWindow(SlateApp);

	const FVector2D ScreenPos = MouseEvent.GetScreenSpacePosition();
	FVirtualCursorOutput Out;
	Core.OnTouchEnded(static_cast<int32_t>(MouseEvent.GetPointerIndex()), ScreenPos.X, ScreenPos.Y, FPlatformTime::Seconds(), Out);
	DispatchOutput(SlateApp, Out);
	SyncVisualCursor();

	return Out.bConsumeRawInput;
}

void FVirtualMenuCursorProcessor::RefreshBoundsFromWindow(FSlateApplication& SlateApp)
{
	TSharedPtr<SWindow> ActiveWin = SlateApp.GetActiveTopLevelWindow();
	if (!ActiveWin.IsValid())
	{
		const TArray<TSharedRef<SWindow>>& Windows = SlateApp.GetInteractiveTopLevelWindows();
		if (Windows.Num() > 0)
		{
			ActiveWin = Windows[0];
		}
	}

	if (ActiveWin.IsValid())
	{
		const FVector2D Size = ActiveWin->GetSizeInScreen();
		if (Size.X > 0.0f && Size.Y > 0.0f)
		{
			Core.SetBounds(Size.X, Size.Y);
		}
	}
}

void FVirtualMenuCursorProcessor::DispatchOutput(FSlateApplication& SlateApp, const FVirtualCursorOutput& Output)
{
	for (int32 i = 0; i < Output.ActionCount; ++i)
	{
		const FVirtualCursorAction& Action = Output.Actions[i];
		const FVector2D Pos(Action.Position.X, Action.Position.Y);
		const FVector2D LastPos(Action.LastPosition.X, Action.LastPosition.Y);

		switch (Action.Type)
		{
		case EVirtualCursorActionType::Move:
			InjectMove(SlateApp, Pos, LastPos);
			break;
		case EVirtualCursorActionType::MouseDown:
			if (!InjectButtonDown(SlateApp, Pos, LastPos))
			{
				// A rejected Down must not leave a synthetic button held in later move events.
				SyntheticPressedButtons.Remove(EKeys::LeftMouseButton);
				Core.NotifyMouseDownRejected();
			}
			break;
		case EVirtualCursorActionType::MouseUp:
			InjectButtonUp(SlateApp, Pos, LastPos);
			break;
		default:
			break;
		}
	}
}

bool FVirtualMenuCursorProcessor::InjectMove(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos)
{
	TGuardValue<bool> Guard(bIsInjectingSyntheticMouse, true);

	SlateApp.SetCursorPos(Pos);

	FPointerEvent MoveEvent(
		FSlateApplication::CursorPointerIndex,
		Pos,
		LastPos,
		SyntheticPressedButtons,
		EKeys::Invalid,
		0.0f,
		GetSafeModifierKeys(SlateApp));

	return SlateApp.ProcessMouseMoveEvent(MoveEvent, /*bIsSynthetic=*/true);
}

bool FVirtualMenuCursorProcessor::InjectButtonDown(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos)
{
	TSharedPtr<FGenericWindow> PlatformWindow = ResolveValidPlatformWindow(SlateApp);
	if (!PlatformWindow.IsValid())
	{
		// Do NOT pass nullptr to ProcessMouseButtonDownEvent on UE 4.19 Android.
		UE_LOG(LogTemp, Warning, TEXT("FVirtualMenuCursorProcessor: aborted MouseDown because no valid FGenericWindow was found."));
		return false;
	}

	TGuardValue<bool> Guard(bIsInjectingSyntheticMouse, true);

	SlateApp.SetCursorPos(Pos);
	SyntheticPressedButtons.Add(EKeys::LeftMouseButton);

	FPointerEvent DownEvent(
		FSlateApplication::CursorPointerIndex,
		Pos,
		LastPos,
		SyntheticPressedButtons,
		EKeys::LeftMouseButton,
		0.0f,
		GetSafeModifierKeys(SlateApp));

	return SlateApp.ProcessMouseButtonDownEvent(PlatformWindow, DownEvent);
}

bool FVirtualMenuCursorProcessor::InjectButtonUp(FSlateApplication& SlateApp, const FVector2D& Pos, const FVector2D& LastPos)
{
	// Do not emit an orphaned Up after a Down was rejected or never dispatched.
	if (!SyntheticPressedButtons.Contains(EKeys::LeftMouseButton))
	{
		return false;
	}

	TGuardValue<bool> Guard(bIsInjectingSyntheticMouse, true);

	SyntheticPressedButtons.Remove(EKeys::LeftMouseButton);

	FPointerEvent UpEvent(
		FSlateApplication::CursorPointerIndex,
		Pos,
		LastPos,
		SyntheticPressedButtons,
		EKeys::LeftMouseButton,
		0.0f,
		GetSafeModifierKeys(SlateApp));

	return SlateApp.ProcessMouseButtonUpEvent(UpEvent);
}

TSharedPtr<FGenericWindow> FVirtualMenuCursorProcessor::ResolveValidPlatformWindow(FSlateApplication& SlateApp) const
{
	TSharedPtr<SWindow> ActiveWin = SlateApp.GetActiveTopLevelWindow();
	if (ActiveWin.IsValid() && ActiveWin->GetNativeWindow().IsValid())
	{
		return ActiveWin->GetNativeWindow();
	}

	const TArray<TSharedRef<SWindow>>& Windows = SlateApp.GetInteractiveTopLevelWindows();
	for (const TSharedRef<SWindow>& Win : Windows)
	{
		if (Win->GetNativeWindow().IsValid())
		{
			return Win->GetNativeWindow();
		}
	}

	return TSharedPtr<FGenericWindow>();
}

FModifierKeysState FVirtualMenuCursorProcessor::GetSafeModifierKeys(FSlateApplication& SlateApp) const
{
	TSharedPtr<GenericApplication> PlatformApp = SlateApp.GetPlatformApplication();
	if (PlatformApp.IsValid())
	{
		return PlatformApp->GetModifierKeys();
	}
	return FModifierKeysState();
}

void FVirtualMenuCursorProcessor::SyncVisualCursor()
{
	UVirtualCursorWidget* Widget = CursorWidget.Get();
	if (Widget)
	{
		Widget->UpdateCursorScreenPosition(GetCursorPosition(), Core.IsActive(), Core.IsVirtualLeftButtonDown());
	}
}

void FVirtualMenuCursorProcessor::BindAppLifecycleDelegates()
{
	if (bLifecycleBound)
	{
		return;
	}

	DeactivateHandle = FCoreDelegates::ApplicationWillDeactivateDelegate.AddRaw(this, &FVirtualMenuCursorProcessor::OnAppDeactivated);
	BackgroundHandle = FCoreDelegates::ApplicationWillEnterBackgroundDelegate.AddRaw(this, &FVirtualMenuCursorProcessor::OnAppDeactivated);
	ReactivateHandle = FCoreDelegates::ApplicationHasReactivatedDelegate.AddRaw(this, &FVirtualMenuCursorProcessor::OnAppReactivated);
	bLifecycleBound = true;
}

void FVirtualMenuCursorProcessor::UnbindAppLifecycleDelegates()
{
	if (!bLifecycleBound)
	{
		return;
	}

	FCoreDelegates::ApplicationWillDeactivateDelegate.Remove(DeactivateHandle);
	FCoreDelegates::ApplicationWillEnterBackgroundDelegate.Remove(BackgroundHandle);
	FCoreDelegates::ApplicationHasReactivatedDelegate.Remove(ReactivateHandle);
	bLifecycleBound = false;
}

void FVirtualMenuCursorProcessor::OnAppDeactivated()
{
	// Cancel any in-flight touch and release a synthetic mouse button before suspension.
	ResetInteraction();
}

void FVirtualMenuCursorProcessor::OnAppReactivated()
{
	// The deactivation path already cleared stale touch state. On resume, refresh
	// the viewport bounds and redraw the cursor without cancelling a new interaction.
	if (FSlateApplication::IsInitialized())
	{
		RefreshBoundsFromWindow(FSlateApplication::Get());
	}
	SyncVisualCursor();
}
