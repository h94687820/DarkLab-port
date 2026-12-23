// Pure C++ core state machine for Path A virtual menu cursor (UE 4.19 compatible, no engine headers).
// Separates touch-to-mouse transition rules from Slate injection so state logic can be unit-tested cleanly.

#pragma once

#include <cmath>
#include <cstdint>

struct FVirtualCursorPoint
{
	float X;
	float Y;

	FVirtualCursorPoint() : X(0.0f), Y(0.0f) {}
	FVirtualCursorPoint(float InX, float InY) : X(InX), Y(InY) {}
};

enum class EVirtualCursorActionType : uint8_t
{
	None = 0,
	Move,
	MouseDown,
	MouseUp
};

struct FVirtualCursorAction
{
	EVirtualCursorActionType Type;
	FVirtualCursorPoint Position;
	FVirtualCursorPoint LastPosition;

	FVirtualCursorAction()
		: Type(EVirtualCursorActionType::None)
	{
	}

	FVirtualCursorAction(EVirtualCursorActionType InType, const FVirtualCursorPoint& InPos, const FVirtualCursorPoint& InLastPos)
		: Type(InType)
		, Position(InPos)
		, LastPosition(InLastPos)
	{
	}
};

struct FVirtualCursorOutput
{
	static const int32_t MaxActions = 4;

	FVirtualCursorAction Actions[MaxActions];
	int32_t ActionCount;
	bool bConsumeRawInput;

	FVirtualCursorOutput()
		: ActionCount(0)
		, bConsumeRawInput(false)
	{
	}

	void Reset()
	{
		ActionCount = 0;
		bConsumeRawInput = false;
	}

	void AddAction(EVirtualCursorActionType Type, const FVirtualCursorPoint& Pos, const FVirtualCursorPoint& LastPos)
	{
		if (ActionCount < MaxActions)
		{
			Actions[ActionCount++] = FVirtualCursorAction(Type, Pos, LastPos);
		}
	}
};

struct FVirtualCursorConfig
{
	// Relative cursor movement multiplier (trackpad feel).
	float Sensitivity;
	// Max finger travel (pixels) still treated as a click/tap.
	float TapMoveThresholdPx;
	// Max duration (seconds) still treated as a click/tap.
	double TapMaxDurationSeconds;
	// Failsafe timeout if the OS drops TouchEnded without deactivation.
	double StaleTouchTimeoutSeconds;
	// false = trackpad move + tap click (avoids accidental click-while-dragging over buttons).
	// true  = immediate MouseDown on touch start, MouseUp on touch end (cancels click if dragged past TapMoveThresholdPx).
	bool bDirectDownUpMode;

	FVirtualCursorConfig()
		: Sensitivity(1.15f)
		, TapMoveThresholdPx(16.0f)
		, TapMaxDurationSeconds(0.28)
		, StaleTouchTimeoutSeconds(2.5)
		, bDirectDownUpMode(false)
	{
	}
};

class FVirtualMenuCursorCore
{
public:
	static const int32_t InvalidPointerIndex = -1;

	FVirtualMenuCursorCore()
		: bActive(false)
		, bBoundsInitialized(false)
		, BoundsWidth(0.0f)
		, BoundsHeight(0.0f)
		, CursorPos(0.0f, 0.0f)
		, LastCursorPos(0.0f, 0.0f)
		, ActivePointerIndex(InvalidPointerIndex)
		, TouchStartPos(0.0f, 0.0f)
		, LastTouchPos(0.0f, 0.0f)
		, TouchStartTime(0.0)
		, LastTouchEventTime(0.0)
		, TotalTouchDistance(0.0f)
		, bDragging(false)
		, bVirtualLeftButtonDown(false)
		, bClickSuppressedAfterDrag(false)
	{
	}

	void SetConfig(const FVirtualCursorConfig& InConfig)
	{
		Config = InConfig;
	}

	const FVirtualCursorConfig& GetConfig() const
	{
		return Config;
	}

	bool IsActive() const { return bActive; }
	bool HasActivePointer() const { return ActivePointerIndex != InvalidPointerIndex; }
	int32_t GetActivePointerIndex() const { return ActivePointerIndex; }
	bool IsVirtualLeftButtonDown() const { return bVirtualLeftButtonDown; }
	FVirtualCursorPoint GetCursorPos() const { return CursorPos; }
	FVirtualCursorPoint GetLastCursorPos() const { return LastCursorPos; }

	void SetBounds(float Width, float Height)
	{
		if (Width <= 0.0f || Height <= 0.0f)
		{
			return;
		}

		BoundsWidth = Width;
		BoundsHeight = Height;

		if (!bBoundsInitialized)
		{
			bBoundsInitialized = true;
			CursorPos = FVirtualCursorPoint(Width * 0.5f, Height * 0.5f);
			LastCursorPos = CursorPos;
		}
		else
		{
			CursorPos = ClampPoint(CursorPos);
			LastCursorPos = ClampPoint(LastCursorPos);
		}
	}

	void SetActive(bool bInActive, FVirtualCursorOutput& Out)
	{
		Out.Reset();
		if (bActive == bInActive)
		{
			return;
		}

		if (!bInActive)
		{
			ReleaseStuckInteraction(Out);
			bActive = false;
			return;
		}

		bActive = true;
		ActivePointerIndex = InvalidPointerIndex;
		bDragging = false;
		bClickSuppressedAfterDrag = false;
		if (bBoundsInitialized)
		{
			CursorPos = ClampPoint(CursorPos);
			LastCursorPos = CursorPos;
			Out.AddAction(EVirtualCursorActionType::Move, CursorPos, LastCursorPos);
		}
	}

	void OnTouchStarted(int32_t PointerIndex, float X, float Y, double NowSeconds, FVirtualCursorOutput& Out)
	{
		Out.Reset();
		if (!bActive)
		{
			return;
		}

		// Always consume raw touch events while menu cursor is active so buttons beneath
		// the finger do not receive a duplicate native touch click.
		Out.bConsumeRawInput = true;

		// Multi-touch isolation: lock to the first finger touching the menu screen.
		if (ActivePointerIndex != InvalidPointerIndex)
		{
			return;
		}

		ActivePointerIndex = PointerIndex;
		TouchStartPos = FVirtualCursorPoint(X, Y);
		LastTouchPos = TouchStartPos;
		TouchStartTime = NowSeconds;
		LastTouchEventTime = NowSeconds;
		TotalTouchDistance = 0.0f;
		bDragging = false;
		bClickSuppressedAfterDrag = false;

		if (Config.bDirectDownUpMode && !bVirtualLeftButtonDown)
		{
			bVirtualLeftButtonDown = true;
			Out.AddAction(EVirtualCursorActionType::Move, CursorPos, LastCursorPos);
			Out.AddAction(EVirtualCursorActionType::MouseDown, CursorPos, LastCursorPos);
		}
	}

	void OnTouchMoved(int32_t PointerIndex, float X, float Y, double NowSeconds, FVirtualCursorOutput& Out)
	{
		Out.Reset();
		if (!bActive)
		{
			return;
		}

		Out.bConsumeRawInput = true;

		if (ActivePointerIndex == InvalidPointerIndex || PointerIndex != ActivePointerIndex)
		{
			return;
		}

		const float DX = X - LastTouchPos.X;
		const float DY = Y - LastTouchPos.Y;
		LastTouchPos = FVirtualCursorPoint(X, Y);
		LastTouchEventTime = NowSeconds;

		const float StepDist = std::sqrt(DX * DX + DY * DY);
		TotalTouchDistance += StepDist;

		if (StepDist <= 0.0f)
		{
			return;
		}

		if (!bDragging && TotalTouchDistance > Config.TapMoveThresholdPx)
		{
			bDragging = true;

			// In direct mode, dragging past tap threshold releases any held button before moving,
			// preventing accidental drag-hold clicks or stuck hover/pressed states.
			if (Config.bDirectDownUpMode && bVirtualLeftButtonDown)
			{
				bVirtualLeftButtonDown = false;
				bClickSuppressedAfterDrag = true;
				Out.AddAction(EVirtualCursorActionType::MouseUp, CursorPos, LastCursorPos);
			}
		}

		// In trackpad mode move smoothly immediately (even tiny moves improve precision).
		// In direct mode only move cursor once drag exceeds slop so a jittery tap stays on target.
		if (!Config.bDirectDownUpMode || bDragging)
		{
			LastCursorPos = CursorPos;
			CursorPos = ClampPoint(FVirtualCursorPoint(
				CursorPos.X + DX * Config.Sensitivity,
				CursorPos.Y + DY * Config.Sensitivity));
			Out.AddAction(EVirtualCursorActionType::Move, CursorPos, LastCursorPos);
		}
	}

	void OnTouchEnded(int32_t PointerIndex, float X, float Y, double NowSeconds, FVirtualCursorOutput& Out)
	{
		Out.Reset();
		if (!bActive)
		{
			return;
		}

		Out.bConsumeRawInput = true;

		if (ActivePointerIndex == InvalidPointerIndex || PointerIndex != ActivePointerIndex)
		{
			return;
		}

		const float DX = X - LastTouchPos.X;
		const float DY = Y - LastTouchPos.Y;
		TotalTouchDistance += std::sqrt(DX * DX + DY * DY);
		const double Duration = NowSeconds - TouchStartTime;

		if (Config.bDirectDownUpMode)
		{
			if (bVirtualLeftButtonDown)
			{
				bVirtualLeftButtonDown = false;
				Out.AddAction(EVirtualCursorActionType::MouseUp, CursorPos, LastCursorPos);
			}
		}
		else
		{
			const bool bIsTap = !bDragging &&
				(TotalTouchDistance <= Config.TapMoveThresholdPx) &&
				(Duration <= Config.TapMaxDurationSeconds);

			if (bIsTap && !bVirtualLeftButtonDown && !bClickSuppressedAfterDrag)
			{
				// Emit exact ordered sequence: Move (ensure hit/hover target), Down, Up.
				Out.AddAction(EVirtualCursorActionType::Move, CursorPos, LastCursorPos);
				bVirtualLeftButtonDown = true;
				Out.AddAction(EVirtualCursorActionType::MouseDown, CursorPos, LastCursorPos);
				bVirtualLeftButtonDown = false;
				Out.AddAction(EVirtualCursorActionType::MouseUp, CursorPos, LastCursorPos);
			}
		}

		ResetPointerState();
	}

	void OnLostTouchOrDeactivated(FVirtualCursorOutput& Out)
	{
		Out.Reset();
		ReleaseStuckInteraction(Out);
	}

	void Tick(double NowSeconds, FVirtualCursorOutput& Out)
	{
		Out.Reset();
		if (!bActive || ActivePointerIndex == InvalidPointerIndex)
		{
			return;
		}

		if (Config.StaleTouchTimeoutSeconds > 0.0 &&
			(NowSeconds - LastTouchEventTime) > Config.StaleTouchTimeoutSeconds)
		{
			ReleaseStuckInteraction(Out);
		}
	}

	// Called when Slate refuses to inject a Down event (e.g., invalid PlatformWindow).
	// Keeps internal button state strictly consistent with Slate.
	void NotifyMouseDownRejected()
	{
		bVirtualLeftButtonDown = false;
	}

private:
	void ReleaseStuckInteraction(FVirtualCursorOutput& Out)
	{
		if (bVirtualLeftButtonDown)
		{
			bVirtualLeftButtonDown = false;
			Out.AddAction(EVirtualCursorActionType::MouseUp, CursorPos, LastCursorPos);
		}
		ResetPointerState();
	}

	void ResetPointerState()
	{
		ActivePointerIndex = InvalidPointerIndex;
		TotalTouchDistance = 0.0f;
		bDragging = false;
		bClickSuppressedAfterDrag = false;
	}

	FVirtualCursorPoint ClampPoint(const FVirtualCursorPoint& P) const
	{
		if (!bBoundsInitialized)
		{
			return P;
		}
		float CX = P.X < 0.0f ? 0.0f : (P.X > BoundsWidth ? BoundsWidth : P.X);
		float CY = P.Y < 0.0f ? 0.0f : (P.Y > BoundsHeight ? BoundsHeight : P.Y);
		return FVirtualCursorPoint(CX, CY);
	}

private:
	FVirtualCursorConfig Config;
	bool bActive;
	bool bBoundsInitialized;
	float BoundsWidth;
	float BoundsHeight;
	FVirtualCursorPoint CursorPos;
	FVirtualCursorPoint LastCursorPos;
	int32_t ActivePointerIndex;
	FVirtualCursorPoint TouchStartPos;
	FVirtualCursorPoint LastTouchPos;
	double TouchStartTime;
	double LastTouchEventTime;
	float TotalTouchDistance;
	bool bDragging;
	bool bVirtualLeftButtonDown;
	bool bClickSuppressedAfterDrag;
};
