import { Component, OnInit, ViewChild, ElementRef, AfterViewChecked, Input, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClientModule } from '@angular/common/http';
import { Router } from '@angular/router';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatListModule } from '@angular/material/list';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatChipsModule } from '@angular/material/chips';
import { MatSelectModule } from '@angular/material/select';
import { MatMenuModule } from '@angular/material/menu';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { ChatService, ChatMessage, ChatRequest } from './chat.service';
import { SessionService, ChatSession } from '../services/session.service';
import { ConfirmDialogComponent } from '../shared/confirm-dialog.component';
import { TranscriptSelectorComponent } from './transcript-selector.component';

interface DisplayMessage {
  role: string;
  content: string;
  timestamp: Date;
  citations?: string[];
  action?: string;
  actionResult?: any;
}

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    HttpClientModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatListModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatChipsModule,
    MatSelectModule,
    MatMenuModule,
    MatDialogModule,
    MatSnackBarModule,
    ConfirmDialogComponent,
    TranscriptSelectorComponent
  ],
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.scss']
})
export class ChatComponent implements OnInit, AfterViewChecked, OnChanges {
  @ViewChild('messageContainer') private messageContainer!: ElementRef;
  @Input() meetingId?: string;

  messages: DisplayMessage[] = [];
  currentMessage = '';
  sessionId = '';
  isLoading = false;
  private shouldScrollToBottom = false;
  selectedTranscripts: string[] = [];

  // Session management
  sessions: ChatSession[] = [];
  currentSession?: ChatSession;

  constructor(
    private chatService: ChatService,
    private sessionService: SessionService,
    private dialog: MatDialog,
    private router: Router,
    private snackBar: MatSnackBar
  ) { }

  ngOnInit() {
    // Get or create session
    let currentSession = this.sessionService.getCurrentSession();

    if (!currentSession) {
      // Create new session, optionally linked to meeting
      this.sessionId = this.sessionService.createSession(this.meetingId);
      currentSession = this.sessionService.getCurrentSession();
    } else {
      this.sessionId = currentSession.id;

      // If meetingId is provided and session isn't linked, create new session
      if (this.meetingId && currentSession.meetingId !== this.meetingId) {
        this.sessionId = this.sessionService.createSession(this.meetingId);
        currentSession = this.sessionService.getCurrentSession();
      }
    }

    // Load session history
    this.loadSessionHistory();

    // Subscribe to session changes
    this.sessionService.currentSession$.subscribe(session => {
      this.currentSession = session;
      if (session && session.id !== this.sessionId) {
        this.sessionId = session.id;
        this.loadSessionHistory();
      }
    });

    // Load all sessions for selector
    this.loadSessions();
  }

  ngOnChanges(changes: SimpleChanges) {
    // If meetingId changes, create or switch to appropriate session
    if (changes['meetingId'] && !changes['meetingId'].firstChange) {
      const newMeetingId = changes['meetingId'].currentValue;
      if (newMeetingId) {
        // Check if there's already a session for this meeting
        const existingSession = this.sessionService.getAllSessions()
          .find(s => s.meetingId === newMeetingId);

        if (existingSession) {
          this.sessionService.switchSession(existingSession.id);
        } else {
          this.sessionId = this.sessionService.createSession(newMeetingId);
        }
        this.loadSessionHistory();
      }
    }
  }

  ngAfterViewChecked() {
    if (this.shouldScrollToBottom) {
      this.scrollToBottom();
      this.shouldScrollToBottom = false;
    }
  }

  loadSessionHistory() {
    const session = this.sessionService.getCurrentSession();
    // Always load from session to ensure single source of truth
    this.messages = session?.messages || [];
    if (this.messages.length > 0) {
      this.shouldScrollToBottom = true;
    }
  }

  sendMessage() {
    if (!this.currentMessage.trim() || this.isLoading) {
      return;
    }

    // Check if message requires transcript context but none selected
    const messageText = this.currentMessage.toLowerCase();
    const requiresTranscript = messageText.includes('ticket') ||
      messageText.includes('create') ||
      messageText.includes('generate') ||
      messageText.includes('meeting') ||
      messageText.includes('transcript');

    if (requiresTranscript && this.selectedTranscripts.length === 0) {
      this.snackBar.open('Please select at least one transcript to generate tickets or search meeting content', 'Close', {
        duration: 4000,
        horizontalPosition: 'center',
        verticalPosition: 'top'
      });
      return;
    }

    // Add user message to session storage only (not to local array to avoid duplicates)
    const userMessage: DisplayMessage = {
      role: 'user',
      content: this.currentMessage,
      timestamp: new Date()
    };

    // Add to session service
    this.sessionService.addMessage(userMessage);

    // Update local messages from session to ensure sync
    this.messages = this.sessionService.getCurrentSession()?.messages || [];
    this.shouldScrollToBottom = true;

    const messageToSend = this.currentMessage;
    this.currentMessage = '';
    this.isLoading = true;

    const request: ChatRequest = {
      message: messageToSend,
      sessionId: this.sessionId,
      stream: false,
      selectedTranscripts: this.selectedTranscripts.length > 0 ? this.selectedTranscripts : undefined
    };

    this.chatService.sendMessage(request).subscribe({
      next: (response) => {
        const agentMessage: DisplayMessage = {
          role: 'agent',
          content: response.response,
          timestamp: new Date(),
          citations: response.citations,
          action: response.action,
          actionResult: response.actionResult
        };

        // Add to session service
        this.sessionService.addMessage(agentMessage);

        // Update local messages from session to ensure sync
        this.messages = this.sessionService.getCurrentSession()?.messages || [];
        this.isLoading = false;
        this.shouldScrollToBottom = true;

        // Handle navigation hints
        this.handleNavigationHint(response.actionResult);
      },
      error: (err) => {
        console.error('Error sending message:', err);
        const errorMessage: DisplayMessage = {
          role: 'agent',
          content: 'Sorry, I encountered an error processing your message. Please try again.',
          timestamp: new Date()
        };

        // Add to session service
        this.sessionService.addMessage(errorMessage);

        // Update local messages from session to ensure sync
        this.messages = this.sessionService.getCurrentSession()?.messages || [];
        this.isLoading = false;
        this.shouldScrollToBottom = true;
      }
    });
  }

  onKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  onTranscriptsSelected(transcripts: string[]) {
    this.selectedTranscripts = transcripts;
    console.log('Selected transcripts:', transcripts);
  }

  clearChat() {
    this.sessionService.clearCurrentSession();
    // Reload from session to ensure sync
    this.messages = this.sessionService.getCurrentSession()?.messages || [];
  }

  private scrollToBottom() {
    try {
      if (this.messageContainer) {
        this.messageContainer.nativeElement.scrollTop = this.messageContainer.nativeElement.scrollHeight;
      }
    } catch (err) {
      console.error('Error scrolling to bottom:', err);
    }
  }

  isSendDisabled(): boolean {
    return !this.currentMessage.trim() || this.isLoading;
  }

  // Session management methods
  loadSessions() {
    this.sessions = this.sessionService.getAllSessions();
  }

  onSessionChange(sessionId: string) {
    this.sessionService.switchSession(sessionId);
    this.loadSessionHistory();
  }

  createNewSession() {
    const newSessionId = this.sessionService.createSession();
    this.sessionId = newSessionId;
    this.loadSessions();
    this.loadSessionHistory();
  }

  renameSession() {
    if (!this.currentSession) return;

    const newName = prompt('Enter new session name:', this.currentSession.name);
    if (newName && newName.trim()) {
      this.sessionService.renameSession(this.currentSession.id, newName.trim());
      this.loadSessions();
    }
  }

  async deleteSession() {
    if (!this.currentSession) return;

    const dialogRef = this.dialog.open(ConfirmDialogComponent, {
      data: {
        title: 'Delete Session',
        message: `Are you sure you want to delete "${this.currentSession.name}"? This cannot be undone.`
      }
    });

    const confirmed = await dialogRef.afterClosed().toPromise();
    if (confirmed) {
      this.sessionService.deleteSession(this.currentSession.id);
      this.loadSessions();
      this.loadSessionHistory();
    }
  }

  getCurrentSessionName(): string {
    return this.currentSession?.name || 'No Session';
  }

  /**
   * Handle navigation hints from chat responses.
   * Shows a snackbar with option to navigate to relevant tab.
   */
  private handleNavigationHint(actionResult: any) {
    if (!actionResult || !actionResult.navigation_hint) {
      return;
    }

    const hint = actionResult.navigation_hint;
    const ticketCount = actionResult.count || (actionResult.tickets?.length || 0);

    let message = '';
    let route = '';

    if (hint === 'tickets' && ticketCount > 0) {
      message = `Found ${ticketCount} ticket${ticketCount > 1 ? 's' : ''}. View in Tickets tab?`;
      route = '/tickets';
    } else if (hint === 'meetings' && ticketCount > 0) {
      message = `Found ${ticketCount} meeting${ticketCount > 1 ? 's' : ''}. View in Meetings tab?`;
      route = '/meetings';
    }

    if (message && route) {
      const snackBarRef = this.snackBar.open(message, 'View', {
        duration: 5000,
        horizontalPosition: 'center',
        verticalPosition: 'bottom'
      });

      snackBarRef.onAction().subscribe(() => {
        this.router.navigate([route]);
      });
    }
  }
}
